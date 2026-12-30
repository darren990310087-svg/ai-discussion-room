"""手機連線：配對、鑰匙、手機能做和不能做的事。全部用假的 Tailscale，不會動到真的設定。"""
import gzip, http.client, json, os, re, sys, tempfile, threading, time
sys.path.insert(0, r"C:\claude\AI討論\app")
import storage
from unittest import mock
assert "phones.json" not in os.listdir(storage.APP_DIR) if os.path.isdir(storage.APP_DIR) else True, "要用測試專用的 APPDATA"
os.makedirs(storage.APP_DIR, exist_ok=True)
import engine, main, phone, providers

calls, reply = [], {"status": '{"BackendState": "Running", "Self": {"DNSName": "PC.tail1.ts.net."}}', "serve": (True, "")}
phone._exe = lambda: "tailscale"
def ts(*a, timeout=20): calls.append(a); return (True, reply["status"]) if a[0] == "status" else (True, "") if a[-1] == "off" else reply["serve"]
phone._ts = ts
providers.quota_left = lambda *a, **k: None; main.public_config = lambda cfg, wait=True: {"browser_path": "C:\\x", "openai_base_url": "http://x", "dev": True, "dev_source": "C:\\src", "claude_model": "m"}
def until(f):
    for _ in range(200):
        if f(): return True
        time.sleep(.02)
def fails(f, *a):
    try: f(*a)
    except ValueError as e: return str(e)
U = main.STATE["user"] = storage.local_user(); HOST = "pc.tail1.ts.net:8443"; main.STATE["last_beat"] = 1.0
port = main.phone_port(); assert main.phone_port() == port
def req(method, path, body=None, token="", host=HOST, origin=None, **h):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20); h = {"Host": host, **h}
    if token: h["X-Token"] = token
    if origin: h["Origin"] = origin
    c.request(method, path, json.dumps(body).encode() if body is not None else None, h); r = c.getresponse(); raw = r.read(); c.close()
    raw = gzip.decompress(raw) if r.getheader("Content-Encoding") == "gzip" else raw
    try: return r.status, json.loads(raw), r
    except ValueError: return r.status, raw.decode("utf-8", "replace"), r

# 沒打開：什麼都不給，電腦視窗的鑰匙也不能用
assert not phone.is_on() and not phone.wanted() and req("GET", "/")[0] == 403 and req("GET", "/api/state", token=main.TOKEN)[0] == 503
# Tailscale 的每一種狀態都要說得出下一步
for exe, st, sv, want in (("", "", None, "missing"), ("x", "x", None, "error"), ("x", '{"BackendState": "NeedsLogin"}', None, "login"), ("x", '{"BackendState": "Running", "Self": {}}', None, "error"),
                          ("x", reply["status"], (False, "visit https://login.tailscale.com/f/serve?node=1 now"), "consent"), ("x", reply["status"], (False, "boom"), "error"), ("x", reply["status"], (True, ""), "ready")):
    phone._exe = lambda: exe
    reply.update(status=st, serve=sv or reply["serve"]); got = phone._connect(); assert got["state"] == want and (got["note"] or want == "ready"), (want, got)
assert calls[-1] == ("serve", "--bg", "--https=8443", f"http://127.0.0.1:{phone._now['port']}")
phone.start(port); assert until(lambda: phone.status()["state"] == "ready") and phone.wanted() and phone.status()["host"] == "pc.tail1.ts.net"; 
# 手機還沒加入 Tailscale 時要看得出來；加入後自己變成可以配對
peer = lambda os_, on: json.dumps({"BackendState": "Running", "Self": {"DNSName": "PC.tail1.ts.net.", "UserID": 7}, "User": {"7": {"LoginName": "me@x"}}, "Peer": {"k": {"OS": os_, "Online": on}}})
old = reply["status"]; assert phone._connect()["near"] is False and phone._connect()["who"] == ""
for a, on, want in (("windows", True, False), ("android", False, False), ("android", True, True)): reply["status"] = peer(a, on); got = phone._connect(); assert got["near"] is want and got["who"] == "me@x", (a, on)
assert phone.status()["near"] is False; phone._now["at"] = 0; assert until(lambda: phone.status()["near"]) and phone.status()["who"] == "me@x"; reply["status"] = old; print("PASS every Tailscale state says what to do")

# 還沒有手機：接好就直接給代碼；過期自動換，錯太多次作廢的不自動換
c1 = phone.status()["code"]; assert re.fullmatch(r"\d{8}", c1) and phone.status()["code"] == c1
phone._now["until"] = 1; assert phone.status()["code"] not in ("", c1)
phone._now.update(code="", until=0, tries=5); assert phone.status()["code"] == ""; phone._now["tries"] = 0
m = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "phone", "AndroidManifest.xml"), encoding="utf-8").read(); assert f'versionCode="{phone.APK}" android:versionName="{phone.APK_NAME}"' in m and phone.trim({})["apk"] == phone.APK; 
java = lambda n, f: re.search(r"Pattern\.compile\((.+)\);", next(x for x in open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "phone", f), encoding="utf-8") if f" {n} = " in x))[1]
link = "".join(json.loads(x) for x in java("LINK", "Scan.java").replace("MainActivity.HOST.pattern()", java("HOST", "MainActivity.java")).split(" + "))   # 手機版認得的 QR 碼，要跟電腦畫的一樣
g = re.fullmatch(link, "https://pc.tail1.ts.net:8443/pair.html#12345678"); assert g and (g[1], g[3]) == ("pc.tail1.ts.net", "12345678") and not re.fullmatch(link, "https://evil.com:8443/pair.html#12345678") and "qrSvg(`https://${p.host}:8443/pair.html#${p.code}`)" in open(os.path.join(main.UI_DIR, "app.js"), encoding="utf-8").read(); print("PASS code without a click")

# 配對：沒按配對不行、錯 5 次作廢、過期作廢、只能用一次；檔案裡只有雜湊
pair = lambda code, **k: req("POST", "/api/pair", {"code": code, "name": "我的\n手機" * 30}, **k)
assert pair("")[0] == 400 and pair("00000000")[0] == 400
phone.new_code(); code = phone.status()["code"]; assert re.fullmatch(r"\d{8}", code); wrong = f"{(int(code) + 1) % 10 ** 8:08d}"
assert [pair(wrong)[0] for _ in range(5)] == [400] * 5 and pair(code)[0] == 400 and phone.status()["code"] == ""
phone.new_code(); phone._now["until"] = 1; assert pair(phone._now["code"])[0] == 400
phone.new_code(); code = phone._now["code"]; assert pair(code, host="evil.com:8443")[0] == 403 and pair(code, origin="https://evil.com")[0] == 403 and req("POST", "/api/pair", {"code": code, "x": "x" * 2000})[0] == 400 and req("POST", "/api/pair", [1])[0] == 400
s, j, _ = pair(code[:4] + " " + code[4:], origin="https://" + HOST); T = j["token"]; assert s == 200 and len(T) > 40 and pair(code)[0] == 400
raw = open(phone.PATH, encoding="utf-8").read(); p = phone.status()["phones"]; assert T not in raw and len(p) == 1 and len(p[0]["name"]) == 40 and "\n" not in p[0]["name"] and "hash" not in p[0]; print("PASS pairing")

# 鑰匙、來源、網址都要對；網頁本身沒有秘密，可以拿
assert req("GET", "/pair.html")[0] == 200; r = req("GET", "/" + __import__("urllib.parse").parse.quote("AI協作討論室-手機版.apk")); assert r[0] == 200 and "android.package-archive" in r[2].getheader("Content-Type")
assert req("GET", "/")[0] == 200 and main.TOKEN not in req("GET", "/")[1] and req("GET", "/../main.py")[0] in (400, 404)
for k in ({}, {"token": "x"}, {"token": main.TOKEN}, {"token": T, "host": "evil.com"}, {"token": T, "host": f"127.0.0.1:{port}"}, {"token": T, "origin": "https://evil.com"}): assert req("GET", "/api/debates", **k)[0] == 403 and req("POST", "/api/beat", {}, **k)[0] == 403, k
s, j, _ = req("GET", "/api/state", token=T); c = j["config"]; assert s == 200 and c["remote"] and not c["dev"] and not c["dev_source"] and c["folders"] == [] and not {"browser_path", "openai_base_url"} & set(c), c
assert req("POST", "/api/beat", {}, token=T)[0] == 200 and main.STATE["last_beat"] == 1.0   # 手機不能撐著已經關掉視窗的 App

# 設定：只能改列出來的，程式位置、網址、金鑰改不動，回覆裡也沒有路徑
old = storage.load_config(); s, c, _ = req("POST", "/api/settings", {"reply_words": 321, "final_synthesis": False, "gpt_effort": "low", "claude_model": "opus", "claude_path": "C:\\evil.exe", "gpt_cli_path": "C:\\evil.exe", "gpt_base_url": "https://evil.com", "gpt_api_key": "k", "gpt_auth": "key", "gemini_model": "x"}, token=T)
new = storage.with_device(old, phone.own(phone.pid(T))["set"]); assert storage.load_config() == old   # 只記在這支手機，電腦的不動
assert s == 200 and c["remote"] and "folders" in c and not [k for k in c if k.endswith(("_path", "_base_url", "_enc"))], c
assert {k for k in new if new[k] != old[k]} == {"reply_words", "final_synthesis", "gpt_effort", "claude_model"} and new["reply_words"] == 321
assert req("POST", "/api/settings", {"claude_model": "--evil"}, token=T)[0] == 400 and req("POST", "/api/settings", {"reply_words": 99})[0] == 403 and phone.own(phone.pid(T))["set"]["reply_words"] == 321 and storage.DEVICE_KEYS <= set(storage.DEFAULT_CONFIG); print("PASS settings whitelist")
# 主畫面的選項各記各的；存檔順序顛倒時舊的不能蓋掉新的
storage.save_prefs({"rounds": 2}); prefs = lambda: req("GET", "/api/state", token=T)[1]["config"]["ui_prefs"]; put = lambda r, v: req("POST", "/api/prefs", {"prefs": {"rounds": r, "x": 1}, "rev": v}, token=T)[0]
assert put(6, 20) == 200 and prefs()["rounds"] == 6 and put(5, 10) == 200 and prefs()["rounds"] == 6 and "x" not in prefs() and storage.load_prefs()["rounds"] == 2 and req("POST", "/api/prefs", {"rev": "x"}, token=T)[0] == 400; print("PASS each device keeps its own")

# 沒列出來的一律不行：把 main 裡所有的動作都試一次
assert open(os.path.join(main.UI_DIR, "AI協作討論室-手機版.apk"), "rb").read(2) == b"PK"   # 手機版安裝檔跟著電腦版一起發送
src = open(main.__file__, encoding="utf-8").read(); known = set(re.findall(r'"(/api/[a-z-]+)"', src)); assert len(known) > 12
for x in sorted(known - {"/api/pair"}):
    for m in ("GET", "POST"):
        if x not in (phone.GET if m == "GET" else phone.POST): assert req(m, x, {} if m == "POST" else None, token=T)[0] == 403, (m, x)
D = "/api/debate/" + "a" * 12
for a in ("delete", "revert", "export", "archive", "open", "import", "", "stop/x", "../../settings"): assert not phone.allowed("POST", f"{D}/{a}") and req("POST", f"{D}/{a}", {}, token=T)[0] == 403, a
acts = set(re.findall(r'parts\[4\] == "([a-z-]+)"|act == "([a-z-]+)"', src)); print("PASS default deny", len(known), "paths")

# 資料夾只能選用過的；檔案只能送內容；App 自己的程式只能看
F = tempfile.mkdtemp(); own = os.path.dirname(main.__file__); mk = lambda i, folder, **k: storage.save_debate(U["sub"], {"id": i * 12, "topic": "題目" * 400, "folder": folder, "created": storage.now(), "updated": storage.now(), "participants": [{"ai": "claude"}], "status": "done", "stage": "done", "messages": [], "questions": [], "answers": [], "final": None, "code": None, "files": [], **k})
mk("a", F); mk("b", own); mk("c", os.path.join(F, "不見了")); assert req("GET", "/api/state", token=T)[1]["config"]["folders"] == [F]
got = []; engine.start = lambda *a, **k: got.append(a) or "z" * 12
new = lambda **k: req("POST", "/api/debate", {"topic": "t", "participants": [{"ai": "claude"}], **k}, token=T)
for bad in ({"folder": "C:\\Windows"}, {"folder": own}, {"folder": F + "\\.."}, {"files": [{"name": "a", "path": "C:\\a"}]}, {"files": ["C:\\a"]}): assert new(**bad)[0] == 400 and not got, bad
assert new(folder=F.upper(), device={"claude_path": "C:\\evil.exe"})[0] == 200 and F in got[0] and got[0][-1]["device"]["reply_words"] == 321 and "claude_path" not in got[0][-1]["device"]
n = len(got); assert req("POST", "/api/debate?x=1", {"topic": "t", "participants": [{"ai": "claude"}], "device": {"claude_model": 'x" & calc'}}, token=T)[0] == 200 and len(got) == n + 1 and "calc" not in str(got[-1][-1]["device"]); print("PASS query string cannot skip the check")
# b：只是拿 App 的程式當資料來討論；e：正在改 App 的程式；f：直接寫程式改 App
mk("e", own, code={"folder": own, "changed": [], "status": "approved"}, stage="code_done"); mk("f", own, direct={"kind": "code"}); import rsi
def held(i, act, **k): s, j, _ = req("POST", f"/api/debate/{i * 12}/{act}", k, token=T); return "只能在電腦上操作" in str((j or {}).get("error"))
with mock.patch.object(engine, "start_coding") as go: assert held("b", "code", writer="gpt") and not go.called and not held("b", "code", writer="gpt", folder=F) and go.call_args[0][2] == F   # 沒指定資料夾就會寫進 App
assert not any(held("b", x, text="補充", ai="claude", pct=5) for x in ("add-quota", "say", "answer", "extend", "retry", "drop"))
assert all(held("e", x, text="改") for x in ("feedback", "extend", "resume", "retry", "reload", "code", "say")) and held("f", "rerun") and not held("e", "add-quota", ai="claude", pct=5)
with mock.patch.object(rsi, "using", lambda ai="", sid="": sid == "b" * 12), mock.patch.object(rsi, "add") as add: assert held("b", "say", text="x") and not held("b", "add-quota", ai="claude", pct=5) and add.called
for i in "ef": storage.delete_debate(U["sub"], i * 12)
print("PASS only blocked when it would change the App itself")
for i in "ac": x = storage.load_debate(U["sub"], i * 12); x["usage"] = {}; storage.save_debate(U["sub"], x)
x = storage.load_debate(U["sub"], "a" * 12); x["device"] = {"reply_words": 77, "claude_path": "C:\\evil.exe"}; storage.save_debate(U["sub"], x)
c = engine._session(U, "a" * 12).cfg; assert c["reply_words"] == 77 and "evil" not in c["claude_path"] and engine._session(U, "c" * 12).cfg["reply_words"] != 77   # 手機開的那場，在哪一台繼續都用手機的設定
y = os.path.join(F, "in.json"); json.dump({**x, "id": "d" * 12, "usage": {}, "device": {"claude_model": "--evil"}}, open(y, "w", encoding="utf-8")); assert engine.import_file(U, y) and not storage.load_debate(U["sub"], "d" * 12).get("device")
print("PASS folders and files")

# 省流量：會壓縮，沒變就不重傳
s, j, r = req("GET", D, token=T, **{"Accept-Encoding": "gzip"}); assert s == 200 and r.getheader("Content-Encoding") == "gzip" and j["topic"] and j["tag"]
assert req("GET", f"{D}?tag={j['tag']}", token=T)[1].keys() == {"same", "clock"} and abs(req("GET", D, token=T)[1]["clock"] - time.time()) < 5 and req("GET", f"{D}?tag=x", token=T)[1]["tag"] == j["tag"]; at = lambda: next(x["at"] for x in req("GET", "/api/debates", token=T)[1] if x["id"] == "a" * 12)
a0 = at(); time.sleep(.03); x = storage.load_debate(U["sub"], "a" * 12); x["messages"].append({"agent": "claude", "kind": "note", "body": "新"}); storage.save_debate(U["sub"], x); assert at() > a0 and req("GET", f"{D}?tag={j['tag']}", token=T)[1]["messages"]   # 狀態沒變、只多一句話，另一台也要知道
print("PASS less data")

# 移除手機立刻失效；關掉後鑰匙不能用、入口拆掉；App 結束時記得是開的
mine = phone.status()["phones"][0]["id"]; phone.stop(forget=False); assert phone.wanted() and calls[-1] == ("serve", "--https=8443", "off") and req("GET", "/api/debates", token=T)[0] == 503   # App 正在關：不能說「沒有權限」，手機會把配對資料刪掉
phone.start(port); assert until(lambda: phone.status()["state"] == "ready") and req("GET", "/api/debates", token=T)[0] == 200
phone.new_code(); T2 = pair(phone._now["code"])[1]["token"]; assert req("POST", "/api/unpair", {}, token="x")[0] == 403 and req("POST", "/api/unpair", {}, token=T2)[0] == 200   # 手機自己解除綁定：只移除自己
assert req("GET", "/api/debates", token=T2)[0] == 403 and req("GET", "/api/debates", token=T)[0] == 200 and len(phone.status()["phones"]) == 1; print("PASS phone unpairs only itself")
phone.remove(mine); assert mine not in open(phone.OWN, encoding="utf-8").read(); assert req("GET", "/api/debates", token=T)[0] == 403; phone.stop(); assert not phone.wanted() and not phone.is_on()
open(phone.PATH, "w").write("{壞掉"); assert not phone.wanted() and not phone.check(T); print("PASS removed means blocked")

# 手機沒連上（電腦關機一直等、App 沒開、傳到一半斷線）或離開畫面時，舊畫面要蓋住；電腦版不蓋
import subprocess
JS = open(r"C:\claude\AI討論\app\ui\app.js", encoding="utf-8").read(); cut = lambda a, b: JS[JS.index(a):JS.index(b)]
js = r'''let NET="ok",phone=true,TOKEN="";const document={hidden:false},S={config:{},user:{},touchAt:0},cover={on:false},REMOTE=()=>phone,toast=()=>{},renderAiCards=()=>{},webUI=()=>{},loadHistory=()=>{},loadInfo=()=>{};
const $=(x)=>x==="offCover"?{classList:{toggle:(_,h)=>{cover.on=!h}}}:{value:"x"}, BODY={cut:'{"config":',502:"Bad"};
globalThis.fetch=(u,o)=>NET==="hang"?new Promise((_,no)=>o.signal?.addEventListener("abort",()=>no(o.signal.reason))):NET==="off"?Promise.reject(new TypeError("x")):Promise.resolve(new Response(BODY[NET]||'{"config":{}}',{status:NET==="502"?502:200}));
''' + cut("async function api(", "function toast(") + cut("function offline(", "setInterval(live").replace("6000", "50") + r'''
const out=[],keep=setInterval(()=>{},20);for(const n of ["ok","hang","ok","502","ok","cut","ok","off"]){NET=n;await live();out.push(cover.on)}
NET="ok";document.hidden=true;offline(false);out.push(cover.on);document.hidden=false;await live();out.push(cover.on);console.log(JSON.stringify(out));clearInterval(keep);'''
f = os.path.join(F, "cover.mjs"); open(f, "w", encoding="utf-8").write(js); r = subprocess.run(["node", f], capture_output=True, text=True, encoding="utf-8", timeout=30)
assert json.loads(r.stdout or "0") == [False, True, False, True, False, True, False, True, True, False], (r.stdout, r.stderr[-600:]); print("PASS stale screen is covered")
# 電腦的視窗一關，手機就要馬上斷開（以前要等背景 30 秒後結束）；討論那 30 秒內重開視窗，手機也要接得回來
class Win:
    args, code = [main.WINDOW], None
    def poll(self): return self.code
wins, closed = [], []   # closed：叫 ego 關掉的那一刻還有沒有工作
def opened(*a, **k): wins.append(Win()); return wins[-1]
phone.start(main.phone_port()); assert until(lambda: phone._now["state"] == "ready"), phone._now
with mock.patch.object(main, "open_window", opened), mock.patch.object(main.providers, "warm_up", lambda c: None), mock.patch.object(main.providers, "kill_all", lambda: None), mock.patch.object(main.websearch, "watch_ego", lambda: None), mock.patch.object(main.websearch, "close_ego", lambda: closed.append(bool(main.engine._running))), mock.patch.object(main, "only_one", lambda: main._k.CreateEventW(None, False, False, None)) as _:
    show = []; main.only_one = lambda real=main.only_one: show.append(real()) or show[0]
    t = threading.Thread(target=main.main, daemon=True); t.start(); assert until(lambda: wins and phone._now["state"] == "ready"); time.sleep(.3); assert phone.is_on()
    phone._now.update(state="error", host="", at=0.0); assert until(lambda: phone._now["state"] == "ready"), phone._now   # 剛開機沒接上：沒人打開設定頁也要自己接好
    calls.clear(); wins[0].code = 0; t0 = time.time(); assert until(lambda: not phone.is_on()) and time.time() - t0 < 3 and until(lambda: any(c[-1] == "off" for c in calls)) and t.is_alive() and phone.wanted()
    assert req("GET", "/api/state?fast=1", token="x")[0] == 503   # 還留在背景，但手機已經連不上
    main.STATE["last_beat"] = 0; main._k.SetEvent(show[0]); assert until(lambda: len(wins) == 2 and phone._now["state"] == "ready"), (len(wins), phone._now)
    main.STATE["quit"] = True; wins[1].code = 0; t.join(8); assert not t.is_alive() and not phone.is_on(); main.STATE["quit"] = False
    # 按 X 只是藏到右下角：再開一次 App 會把它叫出來；在圖示選「結束」才馬上停
    said = []; Win.stdin = type("In", (), {"write": lambda self, x: said.append(x.strip()), "flush": lambda self: None})()
    show.clear(); wins.clear(); t = threading.Thread(target=main.main, daemon=True); t.start(); assert until(lambda: b"idle" in said), said
    main.engine._running["x"] = 1; assert until(lambda: b"busy" in said); closed.clear(); time.sleep(2.5); assert not closed; del main.engine._running["x"]; assert until(lambda: closed == [False])   # 有工作時不關 ego，做完就關
    main._k.SetEvent(show[0]); assert until(lambda: b"show" in said) and len(wins) == 1 and t.is_alive()
    main.engine._running["x"] = 1; closed.clear()   # 查到一半就結束 App：也要叫 ego 關掉
    wins[0].code = main.QUIT; t.join(8); del main.engine._running["x"]; assert closed == [True] and not t.is_alive() and not phone.is_on() and len(wins) == 1
print("PASS phone drops when the window closes")
