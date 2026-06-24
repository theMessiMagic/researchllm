from pymongo import MongoClient
from bson import ObjectId
from flask import Flask, render_template, request, redirect, url_for
from apify_client import ApifyClient
from langchain_google_genai import ChatGoogleGenerativeAI
import googleapiclient.discovery
import shutil
import os
import re
from dotenv import load_dotenv
from docx import Document
from pypdf import PdfReader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_community.vectorstores import FAISS

# Load environment variables
load_dotenv()

mongo_uri = os.getenv("MONGO_URI")

client = MongoClient(mongo_uri)

db = client["youtube_notebook"]


videos_collection = db["videos"]
notebooks_collection = db["notebooks"]
sources_collection = db["sources"]

app = Flask(__name__)

# Initialize AI model and YouTube API using your keys from .env
model = ChatGoogleGenerativeAI(model='gemini-2.5-flash-lite')
embeddings = GoogleGenerativeAIEmbeddings(
    model="models/gemini-embedding-001"
)
api_key = os.getenv('GOOGLE_API_KEY')
api_key_yt = os.getenv('YOUTUBE_API_KEY')

youtube = googleapiclient.discovery.build(
    'youtube',
    'v3',
    developerKey=api_key_yt
)

text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=1000,
    chunk_overlap=200
)

@app.route('/new-notebook')
def new_notebook():

    notebook = {
        "title": "Untitled Notebook",
        "sources": [],
        "chat_history": []
    }

    result = notebooks_collection.insert_one(
        notebook
    )

    return redirect(
        url_for(
            "notebook_page",
            notebook_id=str(result.inserted_id)
        )
    )

@app.route('/notebook/<notebook_id>')
def notebook_page(notebook_id):

    notebook = notebooks_collection.find_one(
        {
            "_id": ObjectId(notebook_id)
        }
    )

    if not notebook:
        return "Notebook not found"

    sources = list(
        sources_collection.find(
            {
                "notebook_id": notebook_id
            }
        )
    )

    return render_template(
        "notebook.html",
        notebook=notebook,
        sources=sources,
        chats=notebook.get(
            "chat_history",
            []
        )
    )

@app.route('/')
def index():

    notebooks = list(
        notebooks_collection.find().sort("_id", -1)
    )

    return render_template(
        "index.html",
        notebooks=notebooks
    )

@app.route('/process', methods=['POST'])
def process():

    link = request.form['video_url']

    # 1. Slice video_id from the yt link
    if '&' in link:
        end_index = link.index('&')
    else:
        end_index = None

    try:
        video_id = link[link.index('v=') + 2:end_index]
    except ValueError:
        video_id = link.split('/')[-1].split('?')[0]
    existing = videos_collection.find_one(
    {"video_id": video_id}
)
    if existing:
        return redirect(
            url_for(
                "video_page",
                video_id=video_id
            )
        )
    
    # 2. Fetch subtitles
    apify = ApifyClient(os.getenv("APIFY_TOKEN"))

    run_input = {
        "videoUrl": f"https://www.youtube.com/watch?v={video_id}"
    }

    run = apify.actor(
        "pintostudio/youtube-transcript-scraper"
    ).call(run_input=run_input)

    all_lines = []

    for item in apify.dataset(
        run.default_dataset_id
    ).iterate_items():

        transcript = item["data"]

        for line in transcript:
            all_lines.append(
                line["text"]
            )

    full_text = " ".join(all_lines)
    req = youtube.videos().list(
        part="snippet",
        id=video_id
    )

    response = req.execute()

    title = "YouTube Video"

    if response["items"]:
        title = response["items"][0]["snippet"]["title"]

    # 3. Get video details
    req = youtube.videos().list(
        part='snippet',
        id=video_id
    )

    response = req.execute()

    title = 'Video Summary'
    thumbnail_url = ''
    links_list = []

    if 'items' in response and len(response['items']) > 0:

        video_snippet = response['items'][0]['snippet']

        title = video_snippet.get(
            'title',
            'Video Summary'
        )

        description = video_snippet.get(
            'description',
            ''
        )

        thumbnails = video_snippet.get(
            'thumbnails',
            {}
        )

        thumbnail_url = (
            thumbnails.get('maxres', {}).get('url', '')
            or thumbnails.get('high', {}).get('url', '')
        )

        link_pattern = r'https?://[^\s<>"]+|www\.[^\s<>"]+'

        links_list = re.findall(
            link_pattern,
            description
        )

    # 4. Generate summary
    prompt1 = (
        f'Create a concise, well-structured, and attractive summary '
        f'of the following text: {full_text}. '
        f'Use clear sections or bullet points. '
        f'Do not use markdown code blocks.'
    )

    result = model.invoke(prompt1)

    summary = result.content
    
    
    chunks = text_splitter.split_text(
    full_text
)

    vectorstore = FAISS.from_texts(
        chunks,
        embeddings
    )

    os.makedirs(
        "vectors",
        exist_ok=True
    )

    vectorstore.save_local(
        f"vectors/{video_id}"
    )


    # 5. Save video
    video_doc = {
    "video_id": video_id,
    "title": title,
    "thumbnail_url": thumbnail_url,
    "summary": summary,
    "links_list": links_list,
    "full_text": full_text,
    "chat_history": []
}

    videos_collection.insert_one(video_doc)

    return redirect(
        url_for(
            'video_page',
            video_id=video_id
        )
    )


@app.route('/video/<video_id>', methods=['GET', 'POST'])
def video_page(video_id):

    data = videos_collection.find_one(
        {"video_id": video_id}
    )

    if not data:
        return "Video data not found. Please try submitting the link again."

    if request.method == 'POST':

        user_question = request.form['question']
    
        recent_history = data.get("chat_history", [])[-10:]

        history_text = ""

        for chat in recent_history:
            history_text += f"""
        User: {chat['user']}
        Assistant: {chat['assistant']}
                """
        vector_path = f"vectors/{video_id}"

        if not os.path.exists(vector_path):
            return "Vector index not found. Please re-add this video."
        vectorstore = FAISS.load_local(
            vector_path,
            embeddings,
            allow_dangerous_deserialization=True
        )

        docs = vectorstore.similarity_search(
            user_question,
            k=3
        )

        context = "\n\n".join(
            doc.page_content
            for doc in docs
        )

        prompt2 = f"""
        You are answering questions about a YouTube video.

        Relevant Transcript Parts:

        {context}

        Previous Conversation:

        {history_text}

        Current Question:

        {user_question}

        Instructions:

        1. Answer using the transcript context.
        2. Use previous conversation for understanding references.
        3. If the answer is not in the transcript, say so.
        """

        result = model.invoke(prompt2)

        ai_answer = result.content

        videos_collection.update_one(
            {"video_id": video_id},
            {
                "$push": {
                    "chat_history": {
                        "user": user_question,
                        "assistant": ai_answer
                    }
                }
            }
        )

        data = videos_collection.find_one(
            {"video_id": video_id}
        )

    all_videos = list(
        videos_collection.find().sort("_id", -1)
    )

    return render_template(
        "video.html",
        data=data,
        chat_history=data["chat_history"],
        all_videos=all_videos
    )

@app.route(
    '/add-text/<notebook_id>',
    methods=['POST']
)
def add_text(notebook_id):

    text_content = request.form[
        'text_content'
    ]
    chunks = text_splitter.split_text(
        text_content
    )

    vectorstore = FAISS.from_texts(
        chunks,
        embeddings
    )

    os.makedirs(
        "notebook_vectors",
        exist_ok=True
    )

    vector_path = (
        f"notebook_vectors/{notebook_id}"
    )

    if os.path.exists(vector_path):

        old_vectorstore = FAISS.load_local(
            vector_path,
            embeddings,
            allow_dangerous_deserialization=True
        )

        old_vectorstore.merge_from(
            vectorstore
        )

        old_vectorstore.save_local(
            vector_path
        )

    else:

        vectorstore.save_local(
            vector_path
        )

    source_doc = {
        "notebook_id": notebook_id,
        "source_type": "text",
        "source_name": "Manual Note",
        "content": text_content
    }

    sources_collection.insert_one(
        source_doc
    )
    

    return redirect(
        url_for(
            "notebook_page",
            notebook_id=notebook_id
        )
    )
    
@app.route(
    "/add-youtube/<notebook_id>",
    methods=["POST"]
)
def add_youtube(notebook_id):

    youtube_url = request.form[
        "youtube_url"
    ]
    if "&" in youtube_url:
        end_index = youtube_url.index("&")
    else:
        end_index = None

    try:
        video_id = youtube_url[
            youtube_url.index("v=")+2:end_index
        ]
    except:
        video_id = youtube_url.split("/")[-1]
    apify = ApifyClient(
        os.getenv("APIFY_TOKEN")
    )

    run_input = {
        "videoUrl":
        f"https://www.youtube.com/watch?v={video_id}"
    }

    run = apify.actor(
        "pintostudio/youtube-transcript-scraper"
    ).call(
        run_input=run_input
    )

    all_lines = []
    req = youtube.videos().list(
        part="snippet",
        id=video_id
    )

    response = req.execute()

    title = "YouTube Video"

    if response["items"]:
        title = response["items"][0]["snippet"]["title"]

    for item in apify.dataset(
        run.default_dataset_id
    ).iterate_items():

        transcript = item["data"]

        for line in transcript:

            all_lines.append(
                line["text"]
            )

    full_text = " ".join(
        all_lines
    )
    chunks = text_splitter.split_text(
        full_text
    )

    vectorstore = FAISS.from_texts(
        chunks,
        embeddings
    )

    os.makedirs(
        "notebook_vectors",
        exist_ok=True
    )

    vector_path = (
        f"notebook_vectors/{notebook_id}"
    )
    if os.path.exists(vector_path):

        old_vectorstore = FAISS.load_local(
            vector_path,
            embeddings,
            allow_dangerous_deserialization=True
        )

        old_vectorstore.merge_from(
            vectorstore
        )

        old_vectorstore.save_local(
            vector_path
        )

    else:

        vectorstore.save_local(
            vector_path
        )
    source_doc = {
        "notebook_id": notebook_id,
        "source_type": "youtube",
        "source_name": title,
        "content": full_text
    }
    notebooks_collection.update_one(
        {
            "_id": ObjectId(notebook_id)
        },
        {
            "$set": {
                "title": title
            }
        }
    )
    sources_collection.insert_one(
        source_doc
    )
    return redirect(
        url_for(
            "notebook_page",
            notebook_id=notebook_id
        )
    )
    
@app.route(
    "/chat/<notebook_id>",
    methods=["POST"]
)
def chat(notebook_id):

    question = request.form["question"]
    notebook = notebooks_collection.find_one(
        {
            "_id": ObjectId(notebook_id)
        }
    )

    recent_chats = notebook.get(
        "chat_history",
        []
    )[-10:]
    
    history_text = ""

    for chat in recent_chats:

        history_text += f"""
    User: {chat['user']}
    Assistant: {chat['assistant']}
    """

    vector_path = f"notebook_vectors/{notebook_id}"

    if not os.path.exists(vector_path):
        return "Please add a source first."

    vectorstore = FAISS.load_local(
        vector_path,
        embeddings,
        allow_dangerous_deserialization=True
    )

    results = vectorstore.similarity_search_with_score(
        question,
        k=5
    )

    good_docs = []

    for doc, score in results:

        #if score < 1.0:
        good_docs.append(doc)

    context = "\n\n".join(
        doc.page_content
        for doc in good_docs
    )
    
    if not context:

        return "I could not find relevant information in this notebook."

    prompt = f"""
    You are a helpful study assistant.

    Previous Conversation:

    {history_text}

    Notebook Context:

    {context}

    Current Question:

    {question}

    Instructions:

    1. Use notebook context.
    2. Use previous conversation to understand references.
    3. If information is missing, say:
    "I could not find that information in the notebook."
    4. Explain simply.
    """
    
    try:

        result = model.invoke(prompt)
        answer = result.content

    except Exception as e:

        answer = str(e)
        print(answer)

        if "RESOURCE_EXHAUSTED" in answer:

            answer = """
    ⚠️ Gemini quota exceeded.

    Please wait until your Quota resets and try again.

    The free Gemini API limit has been reached temporarily.
    """

        else:
            answer = str(e)
            
    
    notebooks_collection.update_one(
        {
            "_id": ObjectId(notebook_id)
        },
        {
            "$push": {
                "chat_history": {
                    "user": question,
                    "assistant": answer
                }
            }
        }
    )
    return redirect(
        url_for(
            "notebook_page",
            notebook_id=notebook_id
        )
    )
@app.route(
    "/add-pdf/<notebook_id>",
    methods=["POST"]
)
def add_pdf(notebook_id):

    pdf_file = request.files["pdf"]

    reader = PdfReader(pdf_file)

    full_text = ""

    for page in reader.pages:
        full_text += page.extract_text()
    
    chunks = text_splitter.split_text(
        full_text
    )

    vectorstore = FAISS.from_texts(
        chunks,
        embeddings
    )

    os.makedirs(
        "notebook_vectors",
        exist_ok=True
    )

    vector_path = (
        f"notebook_vectors/{notebook_id}"
    )

    if os.path.exists(vector_path):

        old_vectorstore = FAISS.load_local(
            vector_path,
            embeddings,
            allow_dangerous_deserialization=True
        )

        old_vectorstore.merge_from(
            vectorstore
        )

        old_vectorstore.save_local(
            vector_path
        )

    else:

        vectorstore.save_local(
            vector_path
        )

    source_doc = {
        "notebook_id": notebook_id,
        "source_type": "pdf",
        "source_name": pdf_file.filename,
        "content": full_text
    }
    notebooks_collection.update_one(
        {
            "_id": ObjectId(notebook_id)
        },
        {
            "$set": {
                "title": pdf_file.filename
            }
        }
    )
    sources_collection.insert_one(
        source_doc
    )

    return redirect(
        url_for(
            "notebook_page",
            notebook_id=notebook_id
        )
    )


@app.route(
    "/add-docx/<notebook_id>",
    methods=["POST"]
)
def add_docx(notebook_id):

    file = request.files["docx"]

    doc = Document(file)

    full_text = "\n".join(
        p.text
        for p in doc.paragraphs
    )

    chunks = text_splitter.split_text(
        full_text
    )

    vectorstore = FAISS.from_texts(
        chunks,
        embeddings
    )

    os.makedirs(
        "notebook_vectors",
        exist_ok=True
    )

    vector_path = (
        f"notebook_vectors/{notebook_id}"
    )

    if os.path.exists(vector_path):

        old_vectorstore = FAISS.load_local(
            vector_path,
            embeddings,
            allow_dangerous_deserialization=True
        )

        old_vectorstore.merge_from(
            vectorstore
        )

        old_vectorstore.save_local(
            vector_path
        )

    else:

        vectorstore.save_local(
            vector_path
        )

    source_doc = {
        "notebook_id": notebook_id,
        "source_type": "docx",
        "source_name": file.filename,
        "content": full_text
    }

    notebooks_collection.update_one(
        {
            "_id": ObjectId(notebook_id)
        },
        {
            "$set": {
                "title": file.filename
            }
        }
    )

    sources_collection.insert_one(
        source_doc
    )

    return redirect(
        url_for(
            "notebook_page",
            notebook_id=notebook_id
        )
    )


@app.route('/history')
def history():

    videos = list(
        videos_collection.find().sort("_id", -1)
    )

    return {
        "videos": [
            {
                "title": v["title"],
                "video_id": v["video_id"]
            }
            for v in videos
        ]
    }

@app.route(
    "/delete-source/<source_id>",
    methods=["POST"]
)
def delete_source(source_id):

    source = sources_collection.find_one(
        {
            "_id": ObjectId(source_id)
        }
    )

    notebook_id = source["notebook_id"]

    sources_collection.delete_one(
        {
            "_id": ObjectId(source_id)
        }
    )

    return redirect(
        url_for(
            "notebook_page",
            notebook_id=notebook_id
        )
    )
@app.route(
    "/rename-notebook/<notebook_id>",
    methods=["POST"]
)
def rename_notebook(notebook_id):

    new_title = request.form["title"]

    notebooks_collection.update_one(
        {
            "_id": ObjectId(notebook_id)
        },
        {
            "$set": {
                "title": new_title
            }
        }
    )

    return redirect(
        url_for(
            "notebook_page",
            notebook_id=notebook_id
        )
    )

@app.route(
    "/delete-notebook/<notebook_id>",
    methods=["POST"]
)
def delete_notebook(notebook_id):

    notebooks_collection.delete_one(
        {
            "_id": ObjectId(notebook_id)
        }
    )

    sources_collection.delete_many(
        {
            "notebook_id": notebook_id
        }
    )
    vector_path = (
        f"notebook_vectors/{notebook_id}"
    )

    if os.path.exists(vector_path):
        shutil.rmtree(vector_path)
    return redirect("/")

@app.route(
    "/api/notebooks"
)
def api_notebooks():

    notebooks = list(
        notebooks_collection.find()
    )

    return {
        "notebooks": [
            {
                "id": str(n["_id"]),
                "title": n["title"]
            }
            for n in notebooks
        ]
    }

@app.route(
    "/api/new-notebook",
    methods=["POST"]
)
def api_new_notebook():

    notebook = {
        "title": "Untitled Notebook",
        "chat_history": []
    }

    result = notebooks_collection.insert_one(
        notebook
    )

    return {
        "id": str(
            result.inserted_id
        )
    }

@app.route(
    "/api/notebook/<notebook_id>"
)
def api_notebook(notebook_id):

    notebook = notebooks_collection.find_one(
        {
            "_id": ObjectId(notebook_id)
        }
    )

    sources = list(
        sources_collection.find(
            {
                "notebook_id": notebook_id
            }
        )
    )

    return {
        "id": notebook_id,
        "title": notebook["title"],
        "chat_history": notebook.get(
            "chat_history",
            []
        ),
        "sources": [
            {
                "id": str(source["_id"]),
                "source_name": source["source_name"],
                "source_type": source["source_type"],
                "preview":
                source.get(
                    "content",
                    ""
                )[:150]
            }
            for source in sources
        ]
    }

if __name__ == '__main__':
    app.run(debug=True)