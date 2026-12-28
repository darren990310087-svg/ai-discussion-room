"""App 真的用瀏覽器打開做好的網站：抓得到錯、好的不亂報、連不到這台電腦；流程會先請寫的人修，再給人審。"""
import json, os, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"]); sys.path.insert(0, r"C:\claude\AI討論\app")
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
got, maybe, missed, _ = s.check(bad, todo, shots); text = "\n".join(got)
for want in ("boom is not defined", "none.html，沒有這個網頁", "左右超出", "讀不到 no.png", "用 fetch 或 XMLHttpRequest 讀 data.json"): assert want in text, (want, got)
assert not missed and not any(x.startswith("b.html") for x in got) and [x.split("「")[1].split("」")[0] for x in maybe] == ["沒反應"] and os.path.getsize(os.path.join(shots, "1.png")) > 1000 and not hits, (missed, maybe, hits); print("PASS finds real problems, stays in its box")
assert s.check(good, ["index.html"], shots)[:3] == ([], [], []), s.check(good, ["index.html"], shots); print("PASS good site is quiet")
many = site("many", index_html=HEAD + "<h1>很多檔案的網站</h1>" + "".join(f'<script src="a{k}.js"></script>' for k in range(40)), b_html=HEAD + "<h1>第二頁的內容</h1>" + "".join(f'<script src="a{k}.js"></script>' for k in range(40)), **{f"a{k}_js": f"window.a{k}=1" for k in range(40)})
for _ in range(3): assert s.check(many, ["index.html", "b.html"], shots)[0] == []   # 同時讀很多檔案，不能誤報讀不到
tiny = site("tiny", index_html=HEAD + "<h1>1</h1>", b_html=HEAD); assert s.check(tiny, ["b.html", "index.html"], shots)[0] == ["b.html：畫面是空白的"]   # 字很少不是空白
assert len(s._static('<script type="module" src="/a.js"></script><a href="//cdn.com/x">')) == 2
# 流程：有問題先修；畫面由 Claude 看過才算通過；App 自己的程式不檢查
U = {"sub": "t", "email": "", "name": "t", "picture": ""}; providers.configured = lambda *a: True; providers.quota_left = lambda *a, **k: None
calls, probs, looks = [], [["index.html：讀不到 a.png"], []], [False, True]
def check(folder, todo, shots, alone=True):
    assert alone; open(os.path.join(shots, "1.png"), "wb").write(b"x"); return (probs.pop(0) if probs else []), ["按「甲」沒有看到反應"], [], [(1, "index.html", "甲的攻擊是五"), (2, "index.html#/b", "甲的攻擊是九")]
real, s.check = s.check, check
def fake(ai, system, prompt, cfg, **k):
    ph = "look" if "看做好的網站畫面" in system else "write" if "實際修改" in system else "review"; calls.append((ph, ai, system + prompt, k.get("tools")))
    ok = looks.pop(0) if ph == "look" else True
    return {"text": "<<<FILE index.html>>>\n<title>%d</title><p>內容</p>\n<<<END>>>\n好" % len(calls) if ph == "write" else '```json\n{"approve":%s,"issues":[%s]}\n```' % (str(ok).lower(), "" if ok else '"標題被切掉"'), "in": 1, "out": 1, "cost": 0}
providers.call = fake
def run(ais, writer, **o):
    f = tempfile.mkdtemp(dir=T); i = e.start(U, "做網站", f, [{"ai": a} for a in ais], {"direct": {"kind": "code", "writer": writer, "rounds": 3}, "quota_mode": "tokens", "token_budget": 900000}); end = time.time() + 30
    while (i in e._running or i in e._settling) and time.time() < end: time.sleep(.02)
    for k in range(len(calls) - 1):   # 審查和看畫面同時做，誰先到不一定：排成一樣的順序再比
        if calls[k][0] == "look" and calls[k + 1][0] == "review": calls[k], calls[k + 1] = calls[k + 1], calls[k]
    return storage.load_debate("t", i)
d = run(("claude", "gpt"), "gpt"); seq = [c[0] for c in calls]
assert d["code"]["status"] == "approved" and seq == ["write", "write", "review", "look", "write", "review", "look"], (d["code"]["status"], seq, d["error"])
assert "讀不到 a.png" in calls[1][2] and "標題被切掉" in calls[4][2] and calls[3][3] == "read" and "沒有看到反應" in calls[3][2] and "不可以要求補滿數量" in calls[3][2]
assert "## index.html#/b\n甲的攻擊是九" in calls[2][2] and "兩頁說法不同" in calls[2][2] and e.SITE_RULE in calls[0][2]; print("PASS reviewer sees every page")
assert "# 網站每一頁" not in calls[5][2] and "標題被切掉" not in calls[5][2] and "# 這是複審" in calls[5][2]   # 複審：文字沒變的頁面不重送；畫面的問題由看畫面的人確認
s_ = e.Session.from_data(U, d, storage.load_config()); s_.add(agent="user", kind="feedback", body="狀態用三種"); assert "狀態用三種" in s_.later() and "狀態用三種" in s_.answer_for_ai()
# 真的發生過：看畫面的人不知道使用者後來說了什麼，把照著做的退件
s.check = lambda f, t, sh, alone=True: check(f, t, sh); calls.clear(); looks[:] = [True]; e.feedback(U, d["id"], "狀態只用三種就好"); end = time.time() + 30
while (d["id"] in e._running or d["id"] in e._settling) and time.time() < end: time.sleep(.02)
assert "狀態只用三種就好" in next(c[2] for c in calls if c[0] == "look"); s.check = check
calls.clear(); probs[:] = [["一直壞"]] * 9; d = run(("gemini", "gpt"), "gpt"); assert d["code"]["status"] == "limit" and not any(c[0] in ("look", "review") for c in calls) and len(calls) <= 9, (d["code"]["status"], [c[0] for c in calls]); print("PASS fixed before review")
# 寫的人沒額度修了：別人還是要看過，但有錯不能算通過
calls.clear(); probs[:] = [["一直壞"]] * 9
def costly(ai, *a, **k): r = fake(ai, *a, **k); return {**r, "in": 900000 if ai == "gpt" else 1}
providers.call = costly; d = run(("gemini", "gpt"), "gpt"); assert [c[0] for c in calls] == ["write", "review"] and d["code"]["status"] == "limit", ([c[0] for c in calls], d["code"]["status"])
probs[:] = []; calls.clear(); d = run(("gemini", "gpt"), "gpt"); assert [c[0] for c in calls] == ["write", "review"] and d["code"]["status"] == "approved" and not d.get("limit_reason"), (calls, d["code"]["status"]); print("PASS reviewed even when writer is out")
# 真的發生過：沒有查到真名稱，就拿「武器傷害向」這種方向湊成清單。App 要退回去改；一直改不掉的交給審查的人，不能卡住
for bad, seq in ((1, ["write", "write", "review"]), (9, ["write"] * (e.SITE_FIX_TRIES + 1) + ["review"])):
    n = [0]; calls.clear(); probs[:] = []
    def lazy(ai, system, prompt, cfg, **k):
        r = fake(ai, system, prompt, cfg, **k)
        if "實際修改" in system: n[0] += 1; names = ("武器傷害向", "元素傷害向", "換彈速度向", "東北向") if n[0] <= bad else ("救世主",); r["text"] = "<<<FILE data.js>>>\nconst a=[" + ",".join(f"{{name:'{x}'}}" for x in names) + f"];//{n[0]}\n<<<END>>>\n好"
        return r
    providers.call = lazy; d = run(("gemini", "gpt"), "gpt"); assert [c[0] for c in calls] == seq and d["code"]["status"] == "approved", ([c[0] for c in calls], d["code"]["status"])
    assert "「武器傷害向」、「元素傷害向」、「換彈速度向」等 3 項是方向" in calls[1][2] and "具體原則" in calls[-1][2]
providers.call = fake; print("PASS vague names sent back")
# 按鈕會捲動畫面：拍到的圖不能變成一片空白
real(site("jump", index_html=HEAD + "<h1>會捲動的網站內容</h1>" + "<p>一段文字</p>" * 20 + '<button onclick="document.querySelector(`h1`).scrollIntoView();this.textContent=1">捲</button>'), ["index.html"], shots); assert os.path.getsize(os.path.join(shots, "1.png")) > 9000, os.path.getsize(os.path.join(shots, "1.png"))
# 視窗要裝得下整個網頁，固定在底部的選單才拍得到；#/ 開頭的是同一頁切換畫面，不是壞掉的連結
got, maybe, _, _ = real(site("tall", index_html=HEAD + "<h1>底部有選單的網站</h1><a href='#/home'>首頁</a><a href='#none'>不見</a><script>console.error('高度'+(parent.innerHeight>=innerHeight))</script>"), ["index.html"], shots); assert "高度true" in str(got) and "「不見」" in str(maybe) and "「首頁」" not in str(maybe), (got, maybe)
# 用 # 換頁的網站：每個畫面都要打開；同一類的內頁只看一個，跟首頁一樣的不重複看，每頁都有的錯只說一次
spa = site("spa", index_html=HEAD + """<nav><a href="#/home">首頁</a><a href="#/w?x=1">武器</a><a href="#/w/1">一</a><a href="#/w/2">二</a><a href="#/t">工具</a></nav><main></main><script>console.error("共用的錯")
const go=()=>{const p=location.hash.slice(2);document.querySelector("main").textContent={"w":"武器清單","w/1":"第一把","w/2":"第二把","t":"工具頁"}[p]||"這是首頁";if(p=="t")console.error("工具壞了")};onhashchange=go;go()</script>""")
got, maybe, missed, seen = real(spa, ["index.html"], shots)
assert [(n, t) for _, n, t in seen] == [("index.html", "這是首頁"), ("index.html#/w", "武器清單"), ("index.html#/t", "工具頁"), ("index.html#/w/1", "第一把")] and not missed and got == ["index.html：console.error：共用的錯", "index.html#/t：console.error：工具壞了"] and all(os.path.isfile(os.path.join(shots, f"{n}.png")) for n, *_ in seen), (seen, got); print("PASS opens every view")
# 只有放到網路上才讀的檔案不是錯；一定會讀的還是要抓
G = 'if(/^http/.test(location.protocol)){const s=document.createElement("script");s.src="data.js";document.head.append(s);fetch("up.json").catch(()=>{})}'
g = site("guard", index_html=HEAD + "<h1>內容正常的網站</h1><script src='a.js'></script><img src='no.png'>", a_js=G); got, maybe, _, _ = real(g, ["index.html"], shots)
assert got == ["index.html：讀不到 no.png"] and "data.js" in "".join(maybe) and "up.json" in "".join(maybe), (got, maybe)
# 合成單一檔案：真的打開沒有錯；放不進去的寧可不合成；不能把資料夾外的檔案包進去
one = site("one", index_html='<!DOCTYPE html><html><head><meta charset="utf-8"><link rel="stylesheet" href="a.css"><script defer src="b.js"></script></head><body><!-- <script src="gone.js"></script> --><h1 id="t">x</h1><img src="p.svg"><script src="d.js"></script></body></html>', a_css="h1{color:red;background:url(p.svg)}", d_js='window.D="</script><!-- 甲"', b_js='document.getElementById("t").textContent=window.D+"到了"', p_svg='<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"/>')
t = s.single(one, "index.html"); assert t and "data:image/svg+xml;base64," in t and 'src="d.js"' not in t and t.index("getElementById") > t.index("window.D=")
solo = site("solo", index_html=t); assert real(solo, ["index.html"], shots)[0] == [], real(solo, ["index.html"], shots)
f, _ = e.site_file(one); assert f.endswith(e.ONE_FILE) and open(os.path.join(one, f), encoding="utf-8").read() == t and s.pages(one, ["index.html"])[0] == ["index.html"]
open(os.path.join(T, "secret.css"), "w").write("x"); assert s.single(site("esc", index_html=HEAD + '<link rel="stylesheet" href="../secret.css">'), "index.html") is None
assert s.single(site("dyn", index_html=HEAD + '<script>new Image().src="k.png"</script>', k_png="x"), "index.html") is None and s.single(site("mod", index_html=HEAD + '<script type="module">1</script>'), "index.html") is None and e.site_file(site("two", index_html=HEAD, b_html=HEAD))[0] == "index.html"; print("PASS single file")
srv.shutdown(); print("ALL OK")
