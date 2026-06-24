# 📚 Research LLM

> A powerful multi-source RAG (Retrieval-Augmented Generation) research assistant that lets you chat with your documents, YouTube videos, and notes — all in one place.

---

## ✨ Features

- 🎥 **YouTube Integration** — Paste any YouTube URL to extract its full transcript via Apify and instantly chat with the video content
- 📄 **PDF Support** — Upload PDF files and query them using semantic search
- 📘 **DOCX Support** — Import Word documents as knowledge sources
- 📝 **Plain Text Notes** — Add raw text snippets directly as sources
- 🧠 **RAG Pipeline** — Chunks your content, embeds it with Gemini Embeddings, stores it in a FAISS vector index, and retrieves the most relevant context per query
- 💬 **Conversational Chat** — Full chat history per notebook with context-aware multi-turn conversations
- 🗂️ **Notebook System** — Organize your research into separate notebooks, each with its own sources and chat history
- 🔍 **Search Notebooks** — Filter notebooks by title in real time on the dashboard
- ✏️ **Rename & Delete** — Full CRUD for notebooks and individual sources

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| **Backend** | Python, Flask |
| **LLM** | Google Gemini 2.5 Flash Lite (`langchain-google-genai`) |
| **Embeddings** | Google Gemini Embedding 001 |
| **Vector Store** | FAISS (Facebook AI Similarity Search) |
| **RAG Framework** | LangChain (`langchain-text-splitters`, `langchain-community`) |
| **Database** | MongoDB Atlas (`pymongo`) |
| **YouTube Transcripts** | Apify — `pintostudio/youtube-transcript-scraper` |
| **YouTube Metadata** | YouTube Data API v3 (`google-api-python-client`) |
| **PDF Parsing** | pypdf |
| **DOCX Parsing** | python-docx |
| **Frontend** | Vanilla JS, Tailwind CSS (CDN) |
| **Config** | python-dotenv |

---

## 🧠 How RAG Works Here

```
User adds a source (PDF / DOCX / YouTube / Text)
        │
        ▼
  Full text extracted
        │
        ▼
  Split into chunks (size=1000, overlap=200)
  via RecursiveCharacterTextSplitter
        │
        ▼
  Each chunk embedded using Gemini Embedding 001
        │
        ▼
  Embeddings stored in FAISS vector index (per notebook)
        │
        ▼
  User asks a question
        │
        ▼
  Question embedded → Top-K similar chunks retrieved
        │
        ▼
  Retrieved context + chat history injected into prompt
        │
        ▼
  Gemini 2.5 Flash Lite generates a grounded answer
```

---

## 🚀 Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/your-username/research-llm.git
cd research-llm
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Set up environment variables

Create a `.env` file in the root directory:

```env
MONGO_URI=your_mongodb_atlas_connection_string
GOOGLE_API_KEY=your_google_gemini_api_key
YOUTUBE_API_KEY=your_youtube_data_api_v3_key
APIFY_TOKEN=your_apify_api_token
```

### 4. Run the app

```bash
python app.py
```

Then visit `http://localhost:5000` in your browser.

---

## 📁 Project Structure

```
research-llm/
│
├── app.py                  # Flask backend — all routes and RAG logic
├── requirements.txt        # Python dependencies
├── .env                    # API keys (not committed)
├── .gitignore
│
├── templates/
│   ├── index.html          # Dashboard — notebook list
│   └── notebook.html       # Notebook view — sources + chat
│
├── vectors/                # FAISS indexes for YouTube videos
└── notebook_vectors/       # FAISS indexes for notebooks (auto-created)
```

---

## 🔑 API Keys Required

| Service | Where to Get It |
|---|---|
| Google Gemini API | [Google AI Studio](https://aistudio.google.com/) |
| YouTube Data API v3 | [Google Cloud Console](https://console.cloud.google.com/) |
| Apify Token | [Apify Console](https://console.apify.com/) |
| MongoDB Atlas URI | [MongoDB Atlas](https://www.mongodb.com/atlas) |

---

## 📦 Requirements

```
Flask
pymongo
python-dotenv
apify-client
google-api-python-client
langchain-google-genai
langchain-text-splitters
langchain-community
faiss-cpu
pypdf
python-docx
certifi
```

---

## 🗺️ Roadmap

- [ ] Streaming responses for chat
- [ ] Web URL scraping as a source type
- [ ] Export chat history as PDF/Markdown
- [ ] Source-level citation in answers
- [ ] Authentication and multi-user support

---

## 📄 License

MIT License — feel free to fork, build on, and share.