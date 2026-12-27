import sys, os, json, tempfile, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import storage
tmp = tempfile.mkdtemp()
storage.APP_DIR = tmp
old = os.path.join(tmp, "users", "oldgoogle")
os.makedirs(os.path.join(old, "debates")); os.makedirs(os.path.join(old, "snapshots"))
json.dump({"id": "d1", "topic": "舊的問題", "status": "consensus", "created": 1}, open(os.path.join(old, "debates", "d1.json"), "w", encoding="utf-8"))
json.dump({}, open(os.path.join(old, "snapshots", "d1.json"), "w"))
u = storage.local_user()
print("user", u["sub"], u["name"] != "")
print("history", storage.list_debates("local"))
mine = os.path.dirname(storage.user_dir("local"))
print("snapshot copied", os.path.exists(os.path.join(mine, "snapshots", "d1.json")), "| old kept", os.path.exists(os.path.join(old, "debates", "d1.json")))
storage.delete_debate("local", "d1"); storage.local_user()
print("deleted stays deleted", storage.list_debates("local") == [])
