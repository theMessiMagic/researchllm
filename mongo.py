
from pymongo import MongoClient
import certifi

uri ="mongodb+srv://ajajulmiddyaofficial_db_user:abcd@cluster0.shmuf5n.mongodb.net/?appName=Cluster0"

client = MongoClient(
    uri,
    tls=True,
    tlsCAFile=certifi.where(),
    serverSelectionTimeoutMS=10000
)

try:
    print(client.admin.command("ping"))
    print("CONNECTED")
except Exception as e:
    print("ERROR:")
    print(repr(e))