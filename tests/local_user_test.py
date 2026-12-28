import sys, os, json, tempfile, hashlib
sys.path.insert(0, r"C:\claude\AI討論\app")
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
assert u["sub"] == "local" and u["name"] and [(r["id"], r["topic"]) for r in storage.list_debates("local")] == [("d1", "舊的問題")]
mine = os.path.dirname(storage.user_dir("local"))
print("snapshot copied", os.path.exists(os.path.join(mine, "snapshots", "d1.json")), "| old kept", os.path.exists(os.path.join(old, "debates", "d1.json")))
assert os.path.exists(os.path.join(mine, "snapshots", "d1.json")) and os.path.exists(os.path.join(old, "debates", "d1.json"))   # 還原用的備份也搬、舊的留著
storage.delete_debate("local", "d1"); storage.local_user()
assert storage.list_debates("local") == []; print("PASS")
print("deleted stays deleted", storage.list_debates("local") == [])
