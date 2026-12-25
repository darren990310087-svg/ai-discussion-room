"""App 真的用瀏覽器打開做好的網站：抓得到錯、好的不亂報、連不到這台電腦；流程會先請寫的人修，再給人審。"""
import json, os, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"]); sys.path.insert(0, r"C:\ciaude\AI討論\app")
import engine as e, providers, sitecheck as s, storage
assert storage.APP_DIR.startswith(T)
def site(name, **files):
    d = os.path.join(T, name); os.makedirs(d)
    for n, t in files.items(): open(os.path.join(d, n.replace("_", ".")), "w", encoding="utf-8").write(t)
    return d
hits = []
class H(BaseHTTPRequestHandler):
    def do_GET(self): hits.append(self.path); self.send_response(200); self.end_headers()
    def log_message(self, *a): pass
srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start(); port = srv.server_port
HEAD = '<!DOCTYPE html><html><head><meta charset="utf-8"><title>x</title></head><body>'
bad = site("bad", index_html=HEAD + f'''<h1>這是一個測試用的網站</h1><button onclick="boom()">壞按鈕</button><button id="n">沒反應</button><a href="b.html">好的</a><a href="none.html">不見</a><div style="width:800px">寬</div><img src="no.png">
<script>fetch("data.json").catch(()=>{{}});for(const h of ["127.0.0.1","localhost"])fetch("http://"+h+":{port}/leak",{{mode:"no-cors"}}).catch(()=>{{}})</script>''', b_html=HEAD + "<p>這一頁完全沒有問題的內容</p>")
good = site("good", index_html=HEAD + '''<h1>好的網站，內容正常</h1><button onclick="this.textContent='按過了'">按我</button><a href="#a">跳</a><p id="a">段落</p><script src="d.js"></script><script>document.body.append(window.D.length+" 筆")</script>''', d_js="window.D=[1,2,3]")
shots = os.path.join(T, "shots"); os.mkdir(shots)
todo, why = s.pages(bad, ["index.html"]); assert todo == ["index.html", "b.html"] and not why
assert s.pages(bad, ["a.py"]) == ([], "") and "package.json" in s.pages(site("node", index_html="x", **{"package_json": "{}"}), ["index.html"])[1]
got, maybe, missed = s.check(bad, todo, shots); text = "\n".join(got)
for want in ("boom is not defined", "none.html，沒有這個網頁", "左右超出", "讀不到 no.png", "用 fetch 或 XMLHttpRequest 讀 data.json"): assert want in text, (want, got)
assert not missed and not any(x.startswith("b.html") for x in got) and [x.split("「")[1].split("」")[0] for x in maybe] == ["沒反應"] and os.path.getsize(os.path.join(shots, "1.png")) > 1000 and not hits, (missed, maybe, hits); print("PASS finds real problems, stays in its box")
assert s.check(good, ["index.html"], shots) == ([], [], []), s.check(good, ["index.html"], shots); print("PASS good site is quiet")
tiny = site("tiny", index_html=HEAD + "<h1>1</h1>", b_html=HEAD); assert s.check(tiny, ["b.html", "index.html"], shots)[0] == ["b.html：畫面是空白的"]   # 字很少不是空白
assert len(s._static('<script type="module" src="/a.js"></script><a href="//cdn.com/x">')) == 2
# 流程：有問題先修；畫面由 Claude 看過才算通過；App 自己的程式不檢查
U = {"sub": "t", "email": "", "name": "t", "picture": ""}; providers.configured = lambda *a: True; providers.quota_left = lambda *a, **k: None
calls, probs, looks = [], [["index.html：讀不到 a.png"], []], [False, True]
def check(folder, todo, shots, alone=True):
    assert alone; open(os.path.join(shots, "1.png"), "wb").write(b"x"); return (probs.pop(0) if probs else []), ["按「甲」沒有看到反應"], []
s.check = check
def fake(ai, system, prompt, cfg, **k):
    ph = "look" if "看做好的網站畫面" in system else "write" if "實際修改" in system else "review"; calls.append((ph, ai, prompt, k.get("tools")))
    ok = looks.pop(0) if ph == "look" else True
    return {"text": "<<<FILE index.html>>>\n<title>%d</title><p>內容</p>\n<<<END>>>\n好" % len(calls) if ph == "write" else '```json\n{"approve":%s,"issues":[%s]}\n```' % (str(ok).lower(), "" if ok else '"標題被切掉"'), "in": 1, "out": 1, "cost": 0}
providers.call = fake
def run(ais, writer, **o):
    f = tempfile.mkdtemp(dir=T); i = e.start(U, "做網站", f, [{"ai": a} for a in ais], {"direct": {"kind": "code", "writer": writer, "rounds": 3}, "quota_mode": "tokens", "token_budget": 900000}); end = time.time() + 30
    while (i in e._running or i in e._settling) and time.time() < end: time.sleep(.02)
    return storage.load_debate("t", i)
d = run(("claude", "gpt"), "gpt"); seq = [c[0] for c in calls]
assert d["code"]["status"] == "approved" and seq == ["write", "write", "review", "look", "write", "review", "look"], (d["code"]["status"], seq, d["error"])
assert "讀不到 a.png" in calls[1][2] and "標題被切掉" in calls[4][2] and calls[3][3] == "read" and "沒有看到反應" in calls[3][2]
calls.clear(); probs[:] = [["一直壞"]] * 9; d = run(("gemini", "gpt"), "gpt"); assert d["code"]["status"] == "limit" and not any(c[0] in ("look", "review") for c in calls) and len(calls) <= 9, (d["code"]["status"], [c[0] for c in calls]); print("PASS fixed before review")
srv.shutdown(); print("ALL OK")
