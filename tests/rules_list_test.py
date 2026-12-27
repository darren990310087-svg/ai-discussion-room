import os, sys, json, tempfile, threading, urllib.request, urllib.error
T = tempfile.mkdtemp(); os.environ["APPDATA"] = T
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import storage, engine, main
from http.server import ThreadingHTTPServer
assert storage.APP_DIR.startswith(T)
w = lambda n, s: (open(os.path.join(T, n), "w", encoding="utf-8").write(s), os.path.join(T, n))[1]
a, b = w("a.md", "規則A"), w("b.md", "規則B")
bad = os.path.join(T, "x.bin"); open(bad, "wb").write(b"\0\0")
# 舊設定搬家
json.dump({"rules_path": a}, open(storage.CONFIG_PATH, "w"))
assert storage.load_config()["rules_paths"] == [a]
srv = ThreadingHTTPServer(("127.0.0.1", 0), main.Handler); main.TOKEN = "dev"; main.STATE["port"] = srv.server_port
main.STATE["user"] = {"sub": "t", "email": "", "name": "t", "picture": ""}
main.providers.configured = lambda *x: True; main.providers.cli_state = lambda *x: {}
threading.Thread(target=srv.serve_forever, daemon=True).start()
def post(p, d):
    q = urllib.request.Request(f"http://127.0.0.1:{srv.server_port}{p}", json.dumps(d).encode(), {"X-Token": "dev"})
    try: return json.load(urllib.request.urlopen(q))
    except urllib.error.HTTPError as e: return json.load(e)
main.pick = lambda k: [a, b]
r = post("/api/rules", {}); assert [f["name"] for f in r["rules"]["talk"]["files"]] == ["a.md", "b.md"], r
assert storage.load_config()["rules_paths"] == [a, b]           # 真的存進設定檔
assert "rules_path" not in json.load(open(storage.CONFIG_PATH, encoding="utf-8"))
main.pick = lambda k: []; assert len(post("/api/rules", {})["rules"]["talk"]["files"]) == 2   # 取消選檔不變
main.pick = lambda k: [bad]; assert "error" in post("/api/rules", {}) and len(storage.load_config()["rules_paths"]) == 2
main.pick = lambda k: [w(f"m{i}.md", "x") for i in range(4)]; assert "最多" in post("/api/rules", {})["error"]
assert post("/api/rules/view", {"path": a})["text"] == "規則A"
assert "error" in post("/api/rules/view", {"path": storage.CONFIG_PATH})   # 清單外的檔案不能看
g = engine.load_rules("", [a, b]); assert "規則A" in g["content"] and "規則B" in g["content"]
os.remove(b); st = engine.rules_status([a, b]); assert [f["ok"] for f in st["files"]] == [True, False]
g = engine.load_rules("", [a, b]); assert g["missing"] == "b.md" and g["content"] == "規則A"
r = post("/api/rules", {"remove": b}); assert [f["path"] for f in r["rules"]["talk"]["files"]] == [a] and os.path.exists(a)
w("a.md", "x" * 13000); assert engine.rules_status([a])["over"]
import rules
assert list(rules.BUILTIN) == ["資料比對審核規則", "懷疑原則"]
assert [b["name"] for b in engine.rules_status([])["builtin"]] == list(rules.BUILTIN)
for n, x in rules.BUILTIN.items(): assert post("/api/rules/view", {"path": n})["text"] == x
for own in (None, {"name": "a.md", "content": "規則A"}):   # 不管有沒有自己加規則檔，每個 AI 的指示裡都要有完整的內建規則
    s = engine.Session({"sub": "t", "email": "", "name": "t"}, "q", "", engine.validate_participants([{"ai": a, "role": "general"} for a in main.providers.AI]), {"rules": own}, storage.load_config())
    same = {s.base_system(a, "TASK").split("全程使用繁體中文", 1)[1] for a in s.ais()}
    assert len(s.ais()) == 6 and len(same) == 1, "每個 AI 收到的規則要一模一樣，只有名字和身份不同"
    for a in s.ais():
        p = s.base_system(a, "TASK"); assert all(x in p for x in rules.BUILTIN.values()) and ("規則A" in p) == bool(own) and p.endswith("TASK"), a
        assert len(p) < 12000   # Claude 的指示走命令列，Windows 上限約 32,000 字
# 三種模式各有自己的清單：舊設定先照抄一份，之後分開改；內建的「資料比對」只給討論用
c = storage.load_config(); json.dump({"rules_paths": [a]}, open(storage.CONFIG_PATH, "w")); c = storage.load_config(); assert c["rules_code"] == c["rules_doc"] == [a]
z = w("z.md", "規則Z"); main.pick = lambda k: [z]
r = post("/api/rules", {"mode": "doc"})["rules"]; assert [len(r[k]["files"]) for k in ("talk", "code", "doc")] == [1, 1, 2], r
r = post("/api/rules", {"mode": "code", "remove": a})["rules"]; assert [len(r[k]["files"]) for k in ("talk", "code", "doc")] == [1, 0, 2] and post("/api/rules/view", {"path": z})["text"] == "規則Z"
assert "error" in post("/api/rules", {"mode": "x"}) and [b["name"] for b in r["doc"]["builtin"]] == ["懷疑原則"]
s = engine.Session({"sub": "t", "email": "", "name": "t"}, "q", "", engine.validate_participants([{"ai": "claude"}], 1), {"rules": {"name": "舊", "content": "規則A"}}, storage.load_config())
engine.refresh_rules(s, "", "code"); assert s.data["rules"]["content"]; s.data["rules_kind"] = "talk"; engine.refresh_rules(s, "", "code"); assert not s.data["rules"]; engine.refresh_rules(s, "", "doc"); assert "規則Z" in s.data["rules"]["content"]
s.data.update(stage="coding", code={"writer": "claude"}); x = s.base_system("claude", ""); assert "資料比對審核規則" not in x and "懷疑原則" in x and "其他參與者：沒有" in x
keep = storage._saved_config; storage._saved_config = lambda: None; assert main.public_config(storage.load_config())["rules"]["doc"]["files"] == []; storage._saved_config = keep   # 設定檔暫時讀不到也能開
print("RULES LIST OK")
