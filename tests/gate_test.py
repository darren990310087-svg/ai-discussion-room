# 資料閘道：AI 的說法由 App 用程式核對來源；對不上就退回一次，還是對不上就不能算共識、也要列給使用者看
import guard.sitecustomize  # noqa  單獨執行時也不碰真正的紀錄
import sys, os, time, tempfile
sys.path.insert(0, r"C:\claude\AI討論\app")
import engine as e, gate, providers as p, storage
PAGES = {"https://gov.tw/a": "2025 年台北市人口為 2,480,681 人。\n資料日期 12 月"}; CODE = ["import os", "def pay(x):", '    return "NT$" + round(x, 2)  # 四捨五入', "", "", "", "", "", "", "", "def other(): pass"]
def why(source, quote="", pages=PAGES): return gate.check([{"text": "說法", "source": source, "quote": quote}], "我的預算是三萬元以內", pages, lambda n: CODE if n == "pay.py" else [])[0]
ok = lambda *a: why(*a)["ok"] and not why(*a)["why"]
assert ok("https://gov.tw/a/", "台北市人口為２,480,681人") and ok("https://gov.tw/a#x", "2025 年…2,480,681 人") and ok("使用者", "預算是三萬元") and ok("pay.py:3", "3| return 'NT$' + round(x, 2)") and ok("pay.py", "return “NT$” + round")
for bad in (("https://gov.tw/b", "台北市人口為 2,480,681"), ("https://gov.tw/a", "台北市人口為 2,600,000 人"), ("https://gov.tw/a", ""), ("https://gov.tw/a", "人口"), ("https://gov.tw/a", "……"), ("使用者", "預算是五萬元以內"),
            ("pay.py:3", "return round(x, 3)"), ("pay.py:11", 'return "NT$" + round(x, 2)'), ("沒有這個檔.py:3", "return round(x"), ("某篇知名論文", "研究顯示成長三成"), ("無線電管理規定.pdf", "第三條規定不得轉讓")): assert gate.faked([why(*bad)]), (bad, why(*bad))
for none in ("", "無", "憑記憶", "無（查不到）", "未查證，憑記憶"): assert not why(none)["ok"] and not gate.faked([why(none)])
assert why("常識")["ok"] and why("常識")["why"] and gate.check([{"text": "銷量無法確認", "source": "無"}], "", {}, None) == []; assert why("推理")["ok"] and why("推理")["why"] and why("https://x.com/1", "沒有人看得到的內容", None)["why"] == gate.SOFT[1] and gate.check("亂寫", "", {}, None) is None and gate.check([3, {}, {"text": " "}], "", {}, None) == []
assert gate.cites("見 a/b.py:3-5、b.js:7，時間 12:30，http://x.com:80") [:2] == [("a/b.py", 3, 5), ("b.js", 7, 7)]; print("PASS check")
# AI 看到的是「題目＋回答」：連題目一起抄的不是編造（2026-12-24 真的發生過，三個 AI 都同意了卻不算共識）；只抄題目的不能算使用者說的
ASKED = [("上台大約要講多久？", "10～20 分鐘"), ("你用的是第 9 版嗎？", "")]; asked = lambda q: gate.check([{"text": "t", "source": "使用者", "quote": q}], "題目\n10～20 分鐘", {}, None, None, ASKED)[0]
assert all(asked(q)["ok"] and not asked(q)["why"] for q in ("上台大約要講多久？ A：10～20 分鐘", "上台大約要講多久？10～20 分鐘", "Q：上台大約要講多久？\n  A：10～20 分鐘。", "10～20 分鐘", "上台大約…20 分鐘"))
assert all(asked(q)["ok"] and asked(q)["why"] == gate.SOFT[5] for q in ("上台大約要講多久？", "你用的是第 9 版嗎？")) and gate.faked([asked("上台大約要講多久？30 分鐘")]) and gate.faked([asked("使用者說要講很久")])
assert ok("https://gov.tw/a", "2025 年台北市人口為 2,480,681 人") and ok("https://gov.tw/a", "台北市人口為 2,480,681 人。") and ok("使用者", "預算是三萬元。") and gate._has("價格 100 元", "價格 100") and not gate._has("價格 100 元", "價格 10") and not gate._has("價格 100 元", "價格 10.")   # 句尾多一個句號不算錯；數字要完整
assert ok("pay.py:1,3", "return “NT$” + round") and ok("pay.py:3、11", "def other(): pass") and gate.faked([why("pay.py:10,11", "def pay(x):")]); print("PASS question and answer quoted together")
t, j = e.split_json('好\n```json\n{"stance":"agree","proposal":"P","claims":[{"text":"x","quote":"print("a")"}]}\n```'); assert j == {"stance": "agree", "proposal": "P"}; print("PASS broken quote keeps stance")

# 共識：同意同一份答案就算，換句話說也算；第一輪各自寫的答案要內容接近；有人不同意、來源對不上、還沒表態都不算
class Four(e.Session):
    def __init__(self, *says): self.data = {"folder": "", "messages": [{"agent": a, "kind": "debate", "stance": s, "proposal": x, "claims": c} for a, s, x, c in says]}
    def ais(self): return ["claude", "gpt", "grok"]
A, B, C, bad = "把 a.py 第 3 行的迴圈改成先檢查長度，再逐筆讀取", "同意：讀取之前先確認筆數", "接受這個改法", [why("https://gov.tw/b", "台北市人口為 2,480,681")]
con = lambda *says: Four(*says).consensus()
assert e.sim(A, B) < .55 and con(("claude", "disagree", A, []), ("gpt", "agree", B, []), ("grok", "agree", C, [])) and con(("gpt", "disagree", "舊", []), ("grok", "disagree", A, []), ("claude", "agree", B, []), ("gpt", "agree", C, []))
assert not con(("claude", "open", A, []), ("gpt", "agree", B, []), ("grok", "agree", C, [])) and con(("claude", "open", A, []), ("gpt", "agree", A, []), ("grok", "agree", A, []))
assert not con(("claude", "disagree", A, []), ("gpt", "agree", B, []), ("grok", "disagree", C, [])) and not con(("claude", "disagree", A, bad), ("gpt", "agree", B, []), ("grok", "agree", C, [])) and not con(("claude", "disagree", A, []), ("gpt", "agree", B, [])); print("PASS consensus")

p.configured = lambda *a: True; p.quota_left = lambda *a, **k: None
U = {"sub": "gatetest", "email": "", "name": "T", "picture": ""}; calls = []
import json
def J(claims, stance="agree"): return "內文\n```json\n" + json.dumps({"stance": stance, "proposal": "同一個答案", "claims": claims}, ensure_ascii=False) + "\n```"
GOOD, FAKE, NONE = {"text": "預算三萬", "source": "使用者", "quote": "預算是三萬元"}, {"text": "成長三成", "source": "https://fake.com/x", "quote": "去年成長了三成"}, {"text": "大概很貴", "source": "無"}
def run(reply, folder="", rounds=2, topic="我的預算是三萬元以內", **o):
    calls.clear()
    def fake(ai, system, prompt, cfg, **k):
        calls.append((ai, system, prompt)); return {"text": "【答案】結論 z.py:77" if "會議書記" in system else reply(ai, prompt), "in": 1, "out": 1, "cost": 0}
    p.call = fake; i = e.start(U, topic, folder, [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": False, "max_rounds": rounds, **o})
    while i in e._running or i in e._settling: time.sleep(.02)
    d = storage.load_debate("gatetest", i); assert not d["error"], d["error"]; return d
says = lambda d: [m for m in d["messages"] if m["kind"] == "debate"]; talk = lambda: [c for c in calls if "會議書記" not in c[1] and "關鍵項目" not in c[1]]
d = run(lambda ai, pr: J([GOOD])); assert d["status"] == "consensus" and len(talk()) == len(says(d)) and d["final"]["unsure"] == [] and d["final"]["checked"] == 1 and "資料閘道" in calls[0][1]
d = run(lambda ai, pr: J([GOOD]) if "App 查核沒有通過" in pr else J([FAKE])); assert d["status"] == "consensus" and len(talk()) == 2 * len(says(d)) and d["final"]["unsure"] == []; print("PASS sent back once, fixed")
d = run(lambda ai, pr: J([FAKE])); assert d["status"] == "limit" and len(talk()) == 2 * len(says(d)) == 8 and [c["text"] for c in d["final"]["unsure"]] == ["成長三成"]
assert "App 查核過沒有依據" in calls[-1][2] and "不可以自己改判" in calls[-1][2] and any("【App 查核】這些說法沒有依據" in c[2] for c in talk()); print("PASS made-up source never becomes consensus")
d = run(lambda ai, pr: J([NONE])); assert d["status"] == "consensus" and len(talk()) == len(says(d)) and d["final"]["unsure"][0]["why"] == gate.NONE and d["final"]["checked"] == 0; print("PASS honest unknown is allowed but listed")
d = run(lambda ai, pr: J([GOOD]) if "App 查核沒有通過" in pr else "忘了附 JSON"); assert d["status"] == "consensus" and len(talk()) == 2 * len(says(d)); print("PASS missing proposal sent back")
F = tempfile.mkdtemp(); open(os.path.join(F, "z.py"), "w", encoding="utf-8").write("".join(f"v{n} = {n}\n" for n in range(1, 101)))
sees = lambda txt: "```json\n{\"stance\":\"agree\",\"proposal\":\"" + txt + "\",\"claims\":[]}\n```"
d = run(lambda ai, pr: sees("z.py:50 有錯"), F); assert all(m["claims"][0]["why"] == "沒有人看過這一段" for m in says(d)) and d["status"] == "limit"
d = run(lambda ai, pr: '```json\n{"read":["z.py:40-60"]}\n```' if "你要看的" not in pr and "第一輪" in calls[-1][1] else sees("z.py:50 有錯"), F); assert d["status"] == "consensus" and all(not m["claims"] for m in says(d)), says(d)
assert [c["text"] for c in d["final"]["unsure"]] == ["提到 z.py:77"]; print("PASS unseen line numbers caught, also in the conclusion")
assert all(gate.unread(x) for x in ("Bug 2–5 尚未讀取對應程式，無法確認", "我還沒看過對應程式", "未經雙方直接審查原始程式", "提問：沒看到程式")) and not any(gate.unread(x) for x in ("沒有查到來源", "沒有看到問題", "都看過了，成立", "沒有負載時很快"))
d = run(lambda ai, pr: '```json\n{"read":["z.py:40-60"]}\n```' if "卻說有些地方沒看過" in pr and "z.py:40-60" not in pr else sees("z.py 有錯") if "z.py:40-60" in pr else sees("尚未讀取對應程式，無法確認"), F); assert d["status"] == "consensus" and all("尚未" not in m["proposal"] for m in says(d)) and all(m["reads"] for m in says(d)[:2]); print("PASS told to go and read")
assert e.split_json('好\n{"proposal":"P \\"引號\\"","claims":[{"text":"a","source":"無"}]}')[1]["claims"]; print("PASS json without fence")
s = e.Session(U, "x", F, [{"ai": "claude"}, {"ai": "gpt"}], {"files": [{"name": "附件.txt", "content": "附件裡的一句原文"}]}, storage.load_config()); src = "return total / count"; F2 = tempfile.mkdtemp(); open(os.path.join(F2, "m.py"), "w").write("def f():\n    " + src + "\n"); s.data["folder"] = F2
c = lambda q: s.gate("claude", "好\n```json\n" + json.dumps({"proposal": "p", "claims": [{"text": "t", "source": "使用者", "quote": q}]}, ensure_ascii=False) + "\n```", [])[0][0]["ok"]
assert c(src) and c("附件裡的一句原文") and not c("這句話誰都沒有說過"); print("PASS files count as the user's")
# 真的 AI 檢查出來的 5 個 bug（第 5 個在畫面，另外測）
def stop_when(cond, reply, folder="", **o):
    calls.clear()
    def fake(ai, system, prompt, cfg, **k):
        calls.append((ai, system, prompt))
        if cond(system, prompt): e.stop(sid[0])
        return {"text": reply(ai, system, prompt), "in": 1, "out": 1, "cost": 0}
    p.call = fake; sid = [None]; real = e.uuid.uuid4
    class Fixed: hex = os.urandom(16).hex()
    e.uuid.uuid4 = lambda: Fixed; sid[0] = Fixed.hex[:12]
    try: i = e.start(U, "模糊的問題", folder, [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": False, "max_rounds": 2, **o})
    finally: e.uuid.uuid4 = real
    while i in e._running or i in e._settling: time.sleep(.02)
    return storage.load_debate("gatetest", i)
ask = '好\n```json\n{"questions":[{"q":"%s 想問","options":[]}]}\n```'
d = stop_when(lambda s, pr: "合併成一份問題清單" in pr, lambda ai, s, pr: "結論" if "提案演進" in pr else ask % ai, clarify=True); assert d["stage"] == "done" and d["status"] == "stopped", (d["stage"], d["status"])
d = stop_when(lambda s, pr: "第 2/2 輪" in pr, lambda ai, s, pr: "【答案】結論" if "會議書記" in s else '```json\n{"read":["z.py:1-9"]}\n```' if "第 2/2 輪" in pr else J([GOOD]), F)
assert d["status"] == "stopped" and [m["round"] for m in says(d)] == [1, 1] and d["messages"][-1]["proposal"]
d = stop_when(lambda s, pr: "第 2/2 輪" in pr and calls[-1][0] == "gpt", lambda ai, s, pr: "【答案】結論" if "會議書記" in s else J([GOOD], "disagree").replace("同一個", os.urandom(20).hex())); assert d["status"] == "stopped" and len(says(d)) == 4, d["status"]; print("PASS stop works everywhere")
import websearch; websearch.available = lambda: True; found = []; websearch.search = lambda qs, space="", **k: found.append(qs) or {"ok": True, "results": []}
def half(ai, system, prompt, cfg, **k):
    if ai == "gpt": time.sleep(.2); raise p.ProviderError("壞了")
    return {"text": '好\n```json\n{"simple":true,"questions":[],"search":["要查的"]}\n```', "in": 1, "out": 1, "cost": 0}
p.call = half; i = e.start(U, "題目", "", [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": True, "web": True, "web_engine": "ego"})
while i in e._running or i in e._settling: time.sleep(.02)
d = storage.load_debate("gatetest", i); assert d["status"] == "error" and found == [["要查的"]] and d["messages"][0]["simple"] is True, (d["status"], found); print("PASS one failure keeps the other's search")
import rules; R = tempfile.mkdtemp(); w = lambda n, t: open(os.path.join(R, n), "w", encoding="utf-8").write(t) and os.path.join(R, n)
a, b, c = w("懷疑原則.md", rules.BUILTIN["懷疑原則"] + "\n\n"), w("我的.md", "一律用公制"), w("副本.md", "一律用公制\n"); w("CLAUDE.md", "一律用 公制")
r = e.load_rules(R, [a, b, c]); assert r["name"] == "我的.md" and r["content"].count("公制") == 1 and e.load_rules("", [a]) is None; print("PASS same rules sent once")
old = {"claims": None}; assert "沒有附依據" in gate.note(old) and gate.note({}) == ""
# AI 內建搜尋引用的網頁：App 自己打開核對。測試不連外網，網頁用假的
import websearch as ws, gate, socket, threading, http.server
LONG = "這是網頁上的其他內容。" * 80; page = {"https://a.tw/ok": (LONG + "台灣面積約三萬六千平方公里", ""), "https://a.tw/js": ("載入中", '{"t":"玉山主峰海拔三九五二公尺"}'), "https://a.tw/thin": ("載入中", ""), "https://a.tw/no": (LONG, LONG), "https://a.tw/dead": None}
ck = lambda u, q, o=page: gate.check([{"text": "t", "source": u, "quote": q}], "", None, lambda n: [], o)[0]
r = ck("https://a.tw/ok", "台灣面積約三萬六千平方公里"); assert r["ok"] and not r["why"]
assert ck("https://a.tw/js", "玉山主峰海拔三九五二公尺")["why"] == ""
for u in ("thin", "dead", "沒開過"): r = ck("https://a.tw/" + u, "台灣面積約三萬六千平方公里"); assert r["ok"] and "沒辦法核對" in r["why"], (u, r)
r = ck("https://a.tw/no", "台灣面積約三萬六千平方公里"); assert not r["ok"] and "找不到這段原文" in r["why"] and gate.faked([r])
asked = []; ws.open_pages = lambda us: asked.append(list(us)) or {u: page.get(u) for u in us}; ans = "好\n```json\n" + json.dumps({"proposal": "p", "claims": [{"text": "t", "source": "https://a.tw/no", "quote": "網頁上根本沒有的一句話"}]}, ensure_ascii=False) + "\n```"
for web, eng, ai, want in ((True, "builtin", "claude", 1), (True, "ego", "gemini", 1), (True, "ego", "claude", 0), (False, "builtin", "gemini", 0)):
    asked.clear(); s = e.Session(U, "x", "", [{"ai": "claude"}, {"ai": "gemini"}], {"web": web, "web_engine": eng}, storage.load_config()); bad = s.gate(ai, ans, [])[1]; assert len(asked) == want and bool(bad) == (want == 1 or eng == "ego" and ai == "claude"), (web, eng, ai, asked, bad)
print("PASS cited pages opened and checked")
# 只能連公開網路：本機、內網、別的連接埠、帳密、太長、不是網頁，都不開；轉址到內網也不行
hit = []
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        hit.append(self.path); r = self.path == "/go"; self.send_response(302 if r else 200); self.send_header("Location", "http://169.254.169.254/x") if r else None; self.send_header("Content-Type", "image/png" if self.path == "/img" else "text/html; charset=big5"); self.end_headers(); self.wfile.write("<p>網頁<b>原文</b>在這裡</p><script>var a='\\u7389\\u5c71'</script>".encode("big5"))
    def log_message(self, *a): pass
srv = http.server.HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start(); base = f"http://127.0.0.1:{srv.server_address[1]}"
for u in (base + "/a", "http://localhost/", "http://10.0.0.1/", "http://[::1]/", "http://192.168.1.1/", "https://user:pw@a.tw/", "file:///C:/x", "ftp://a.tw/", "https://a.tw/" + "x" * 300, "http://"): assert ws._open_page(u) is None, u
assert not hit; real = ws._connect; go = [0]
def fake(addr, timeout=None, source=None):   # 假裝 a.tw 是公開網站，其他照原本的檢查
    return socket.create_connection(srv.server_address, timeout) if addr[0] == "a.tw" else real(addr, timeout)
ws._connect = fake; t, raw = ws._open_page("http://a.tw/ok"); assert gate._has(t, "網頁 原文 在這裡") and "玉山" in raw and "玉山" not in t; assert ws._open_page("http://a.tw/img") is None and ws._open_page("http://a.tw/go") is None and hit[-1] == "/go"; ws._connect = real; print("PASS only public pages opened")

# 自我審查找到的：網址後面多寫字、只有網址沒有原文、奇怪的網頁不能卡住、同時核對不能出錯
u = gate.url_of; assert [u(x) for x in ("https://a.tw/ok （官方網站）", "https://a.tw/ok（官網）", "https://zh.wikipedia.org/wiki/Python_(語言)", "https://a.tw/x).", "檔案.py:3")] == ["https://a.tw/ok"] * 2 + ["https://zh.wikipedia.org/wiki/Python_(語言)", "https://a.tw/x", ""]
assert gate.check([{"text": "t", "source": "https://a.tw/ok （官方網站）", "quote": "台灣面積約三萬六千平方公里"}], "", None, None, page)[0]["why"] == ""
P2 = "其他內容 3952 號公車時刻表。" + "很多字。" * 100 + "玉山主峰標高 3,952 公尺,為台灣第一高峰。全民健保於1995年3月1日開辦。"; fd = lambda t: gate.find(P2, t)
assert "台灣第一高峰" in fd("玉山主峰海拔3952公尺，是台灣最高峰") and "開辦" in fd("台灣全民健保於1995年3月1日開辦") and not fd("台灣全民健保於1995年1月1日開辦") and not fd("玉山主峰海拔3953公尺") and not fd("公司成立於 3952 年前的歐洲") and not fd("玉山很高")
for pg, yes in (("全民健保自民國84年3月1日開辦", True), ("全民健保 1995/03/01 開辦", True), ("全民健保 1995-3-12 開辦", False), ("全民健保 1995 年 1 月 1 日成立籌備處,3 月開辦", False)): assert bool(gate.find(pg, "台灣全民健保於1995年3月1日開辦")) == yes, pg
assert gate.find("Python 3.14.0 Release date: Oct. 7, 2025", "Python 3.14.0 release date 2025年10月7日") and gate.find("python 3.14.0 released 7 October 2025", "Python 3.14.0 released 2025-10-07") and not gate.find("Python 3.14.1 released Oct. 7, 2025", "Python 3.14.0 released 2025-10-07")
o = {"https://a.tw/p": (P2, "")}; k = lambda t, s="https://a.tw/p", pg=None: gate.check([{"text": t, "source": s, "quote": ""}], "", pg, None, o)[0]
r = k("玉山主峰海拔3952公尺"); assert r["ok"] and not r["why"] and r["found"] and "標高" in r["quote"]; r = k("玉山主峰海拔3953公尺"); assert r["ok"] and "沒有自動找到" in r["why"] and not r["quote"] and not gate.faked([r])
assert "沒辦法核對" in k("玉山主峰海拔3952公尺", "https://a.tw/dead")["why"] and not k("玉山主峰海拔3952公尺", pg={})["ok"]   # ego 查的一樣要附原文
sy = lambda ai, **o_: e.Session(U, "x", "", [{"ai": "claude"}, {"ai": "gemini"}], o_, storage.load_config()).debate_system(ai, "T"); assert "quote 留空字串" in sy("gemini", web=True, web_engine="ego") and "quote 留空字串" not in sy("claude", web=True, web_engine="ego") and "quote 留空字串" not in sy("gemini", web=False)
import time as tm
for bad_html in ("<script " * 300000, "<" * 2000000, "<style>" * 300000, "\n" * 2000000 + "1", "<noscript>x</noscript>" * 100000):
    t0 = tm.time(); v = ws._visible(bad_html); gate._has(v, "不存在的句子啊啊"); assert tm.time() - t0 < 5, (bad_html[:10], tm.time() - t0)
assert ws._visible("看得到<script>a</script >也<STYLE>b</style>看<b>得</b>到&amp;<script>沒關") == "看得到 也 看 得 到&"
import importlib; importlib.reload(ws); ws._open_page = lambda u_: ("x", ""); errs = []; sys.setswitchinterval(1e-5)
class Now:
    def __init__(s, n): pass
    def __enter__(s): return s
    def __exit__(s, *a): pass
    def map(s, f, xs): return [f(x) for x in xs]
ws.ThreadPoolExecutor = Now
def many(n_):
    try:
        for x in range(1500): assert ws.open_pages([f"https://a.tw/{n_}/{x}", "https://a.tw/same"])["https://a.tw/same"]
    except Exception as x: errs.append(repr(x))
th = [threading.Thread(target=many, args=(x,)) for x in range(4)]; [x.start() for x in th]; [x.join() for x in th]; sys.setswitchinterval(.005); assert not errs, errs; print("PASS self review fixes")
assert not ok("pay.py\n第 3 行", "return round(x, 3)") and ok("pay.py:3\n", "return 'NT$' + round(x, 2)"); print("PASS source with a line break")
# 抄了真的句子，卻拿來撐沒寫在裡面的數字：不能算已核對（真的發生過：推薦筆電的價格）
P = {"https://s.tw": "AERO X16 建議售價 立即折$5,901 網路售價 $53,999\nMSI Cyborg 15 (RTX5060-8G/i7-13620H/C13WFO-288TWNN) 即日起~2027/1/3免費升級至24G記憶體(限量) 售價 4.29 萬 重量 2.4 kg 顯卡 115W 電池 75Whr"}
num = lambda t, q: gate.check([{"text": t, "source": "https://s.tw", "quote": q}], "", P, lambda f: [])[0]["why"]
for t, q in (("AERO 售 $53,999", "建議售價 立即折$5,901"), ("Cyborg 列價 42,900", "MSI Cyborg 15 (RTX5060-8G/i7-13620H"), ("Cyborg 重 1.9 公斤", "重量 2.4 kg 顯卡 115W"), ("顯卡 140W", "重量 2.4 kg 顯卡 115W")): assert num(t, q) == gate.SOFT[6] and "數字" in gate.SOFT[6], (t, num(t, q))
for t, q in (("AERO 售 53999 元", "立即折$5,901 網路售價 $53,999"), ("Cyborg 價格 42,900 元", "售價 4.29 萬 重量"), ("Cyborg 2027/1/3 前免費升級到 24G", "即日起~2027/1/3免費升級至24G記憶體(限量)"), ("Cyborg 用 RTX 5060，2026 年上市", "MSI Cyborg 15 (RTX5060-8G/i7-13620H"), ("電池 75 Wh、2.4 公斤", "重量 2.4 kg 顯卡 115W 電池 75Whr")): assert num(t, q) == "", (t, num(t, q))
assert not gate.lacks("每人 46,767 美元、共 1.2 億元", "每人GDP 4萬6,767美元，總額 1億2,000萬元") and gate.lacks("共 3 億元", "共 3 萬元"); print("PASS number must be in the quote")
class Slow:   # 一次只給一點點的網站：時間上限要有用
    headers = type("H", (), {"get_content_type": lambda s: "text/html", "get_content_charset": lambda s: "utf-8"})()
    def __enter__(self): return self
    def __exit__(self, *a): pass
    def read1(self, n): time.sleep(.02); return b"x"
importlib.reload(ws); ws.PAGE_SECS = .3; ws.urllib.request.OpenerDirector.open = lambda *a, **k: Slow(); t0 = time.time(); assert ws._open_page("http://a.tw/slow") and time.time() - t0 < 3; print("PASS slow page")
print("ALL OK")
