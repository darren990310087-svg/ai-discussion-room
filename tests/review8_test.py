"""Opus 5.6 審查找到的 8 個問題：每個都先重現過再修。全部用假的 AI。"""
import http.client, json, mimetypes, os, sys, tempfile, threading, time
T = tempfile.mkdtemp(); os.environ["APPDATA"] = T
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
mimetypes.init(); mimetypes.add_type("text/plain", ".js")   # 模擬登錄檔被改過的電腦
import storage, providers as p, engine as e, main
assert storage.APP_DIR.startswith(T)
U = {"sub": "local", "email": "", "name": "t", "picture": ""}; p.configured = lambda *a, **k: True
left = {}; p.quota_left = lambda a, *x, **k: left.get(a); log = []; hook = [None]
def fake(ai, system, prompt, cfg, **k):
    ph = "final" if "會議書記" in system else "again" if "判斷清楚" in system or "關鍵項目" in system else "write" if "實際修改" in system else "review" if "程式碼審查" in system else "debate"
    log.append((ph, ai, system + prompt))
    if hook[0]: hook[0](ph, ai)
    b = {"final": "結論\n需要寫程式：是", "write": "<<<FILE a.py>>>\nx = %d\n<<<END>>>\n好" % len(log), "review": '```json\n{"approve":true,"issues":[]}\n```'}.get(ph) or '論點\n```json\n{"stance":"disagree","proposal":"%s"}\n```' % os.urandom(12).hex()
    return {"text": b, "in": 1, "out": 1, "cost": 0}
p.call = fake
def wait(i):
    t = time.time() + 15
    while (i in e._running or i in e._settling) and time.time() < t: time.sleep(.01)
    return storage.load_debate("local", i)
new = lambda **o: e.start(U, "題目", "", [{"ai": a, "cap_pct": 50} for a in ("claude", "gpt", "gemini")], {"quota_mode": "percent", "clarify": False, "drop_on_limit": True, "max_rounds": 4, **o})
said = lambda d, ai: [m["round"] for m in d["messages"] if m["kind"] == "debate" and m["agent"] == ai]

# 1 剩 2% 先退出 → 重置後回來；沒重置就不回來
def quota(reset):
    log.clear(); left.update(claude=90, gpt=90, gemini=10)   # 從 10% 開始：才不會先到自己的 50% 上限
    def h(ph, ai):
        if ph == "debate" and ai == "claude": left["gemini"] = reset if sum(x[:2] == ("debate", "claude") for x in log) > 1 else 1
    hook[0] = h; return wait(new())
d = quota(100); assert len(said(d, "gemini")) > 1 and not d["left"], (said(d, "gemini"), d["left"])
d = quota(1); assert said(d, "gemini") == [1] and list(d["left"]) == ["gemini"]; print("PASS 1 rejoins after the 2% floor")
# 2 曾經額度用完 → 之後手動退出：不會自己回來
hook[0] = None; left.update(gemini=90); i = new(max_rounds=1); d = wait(i); s = e.Session.from_data(U, d, storage.load_config())
s.data["empty"], s.data["left"] = {"gemini": 1}, {}; s.drop("gemini", "執行時發生錯誤"); s.rejoin(); assert "gemini" not in s.ais(); print("PASS 2 manual exit stays out")
# 3 壞掉的紀錄有說明、8 .js 類型一定正確
open(os.path.join(storage.user_dir("local"), "broken.json"), "w").write("{壞"); main.STATE["user"] = U
srv = main.ThreadingHTTPServer(("127.0.0.1", 0), main.Handler); main.STATE["port"] = srv.server_address[1]; threading.Thread(target=srv.serve_forever, daemon=True).start()
def get(path):
    c = http.client.HTTPConnection("127.0.0.1", main.STATE["port"], timeout=5); c.request("GET", path, headers={"X-Token": main.TOKEN}); r = c.getresponse(); return r.status, r.getheader("Content-Type"), r.read().decode()
r = get("/api/debate/broken"); assert r[0] == 400 and "壞掉" in r[2], r; assert get("/api/debate/none")[0] == 404 and get("/api/debates")[0] == 200; print("PASS 3 broken record explained")
assert get("/app.js")[1].startswith("text/javascript") and get("/style.css")[1].startswith("text/css") and get("/")[1].startswith("text/html"); print("PASS 8 script type")
# 4 設定一邊讀一邊存
cfg = storage.load_config(); cfg["reply_words"] = 333; storage.save_config(cfg); storage.save_prefs({"rounds": 7}); done, bad = [False], []
def rd():
    while not done[0]:
        if storage.load_config()["reply_words"] != 333 or storage.load_prefs().get("rounds") != 7: bad.append(1)
th = [threading.Thread(target=rd) for _ in range(3)]; [t.start() for t in th]
try:
    for _ in range(100): storage.save_config(cfg); storage.save_prefs({"rounds": 7})
finally: done[0] = True; [t.join() for t in th]
assert not bad; print("PASS 4 settings survive")
# 5 修正意見：審查的人看得到；停止再繼續也還在
F, FB = tempfile.mkdtemp(), "按鈕一定要改成藍色XYZ"; left.update(claude=90, gpt=90, gemini=90); e.start_coding(U, i, F, "gpt", 1, 300000); wait(i)
assert not any("修正意見（跟上面" in x[2] for x in log); log.clear(); e.feedback(U, i, FB); wait(i); assert all(FB in x[2] for x in log if x[0] in ("review", "write")) and {"review", "write"} <= {x[0] for x in log}
def stop(ph, ai): hook[0] = None; raise p.Cancelled("已停止")
hook[0] = stop; e.feedback(U, i, "再加大字型QQ"); assert wait(i)["code"]["status"] == "stopped"; log.clear(); e.resume(U, i); wait(i); assert any(FB in x[2] and "再加大字型QQ" in x[2] for x in log if x[0] == "write"); print("PASS 5 feedback kept")
# 6 編號和數字裡的 401 / 429 不算
def kind(t):
    try: p._cli_error("grok", t)
    except p.ProviderError as x: return "quota" if isinstance(x, p.QuotaError) else "login" if "尚未登入" in str(x) else "other"
assert [kind(t) for t in ('{"id":"a401bc12-4291-9429","error":"overloaded"}', '{"duration_ms":142933,"error":"overloaded"}', "HTTP 401", "status 429: slow down", '{"code":429}', "Not logged in", "rate limit")] == ["other", "other", "login", "quota", "quota", "login", "quota"]; print("PASS 6 error reasons")
# 7 寫檔照原本的編碼和換行；空檔案建得起來；有內容的檔案不會被清空
G = tempfile.mkdtemp(); at = lambda n: os.path.join(G, n); rb = lambda n: open(at(n), "rb").read()
for n, b in (("s.ps1", "\ufeff甲\r\n乙\r\n".encode()), ("b.bat", "中文\r\n".encode("cp950")), ("u.txt", "中文\n".encode("utf-16")), ("n.py", "x = 1\n".encode()), ("k.py", b"y = 2\n"), ("z.bat", "中文\r\n".encode("cp950"))): open(at(n), "wb").write(b)
B = lambda n, t: f"<<<FILE {n}>>>\n{t}<<<END>>>\n"; refused = []
w = e.apply_file_blocks(G, B("s.ps1", "甲\n丙\n") + B("pkg/__init__.py", "") + B("b.bat", "中文二\n") + B("u.txt", "中文二\n") + B("n.py", "x = 2\n") + B("k.py", "") + B("z.bat", "表情😀\n") + B("new.py", "a = '中'\n"), refused)
assert rb("s.ps1") == "\ufeff甲\r\n丙\r\n".encode() and rb("b.bat") == "中文二\r\n".encode("cp950") and rb("u.txt").decode("utf-16") == "中文二\n" and rb("n.py") == b"x = 2\n" and rb("new.py") == "a = '中'\n".encode() and rb("z.bat") == "表情😀\r\n".encode()
assert rb("pkg/__init__.py") == b"" and "pkg/__init__.py" in w and rb("k.py") == b"y = 2\n" and refused == ["k.py"], (w, refused); print("PASS 7 encoding kept")

# 大檔案沒寫完就不寫入：不管原檔是哪種編碼、新內容有沒有原編碼沒有的字，判斷都一樣
zh, en = "這是一行中文說明文字\n" * 3000, "plain english line\n" * 3000
for body, enc, nl in ((zh, "cp950", "\n"), (zh, "cp950", "\r\n"), (zh, "utf-8", "\n"), (zh, "utf-16", "\n"), (en, "utf-16", "\n"), (en, "utf-8", "\r\n")):
    raw = body.replace("\n", nl).encode(enc)
    for part, extra, ok in ((.6, "", False), (.6, "😀", False), (.95, "", True), (1, "😀", True)):
        open(at("big.txt"), "wb").write(raw); no = []; w = e.apply_file_blocks(G, B("big.txt", body[:int(len(body) * part)] + extra + "\n"), no)
        assert bool(w) == ok == (not no) and (ok or rb("big.txt") == raw), (enc, nl, part, extra, w, no)
print("PASS unfinished big files kept, any encoding")

# 設定檔壞掉或讀不到：不能用預設值把原本的設定蓋掉（RSI 找到的問題）
C, D = storage.CONFIG_PATH, storage.APP_DIR; bads = lambda: sorted(x for x in os.listdir(D) if ".bad-" in x); put = lambda b: open(C, "wb").write(b)
for n, broken in enumerate((b'{"claude_model": "opus", "gpt_api_key_enc": "KEY"', b"", b"\xff\xfe\x00bad", b"[1, 2]")):
    for x in bads(): os.remove(os.path.join(D, x))
    put(broken); c = storage.load_config(); assert c["claude_model"] == storage.DEFAULT_CONFIG["claude_model"]; c["reply_words"] = 300; storage.save_config(c)
    assert len(bads()) == 1 and open(os.path.join(D, bads()[0]), "rb").read() == broken and storage.load_config()["reply_words"] == 300 and storage.config_bad == bads(), (n, bads())
p.cli_state = lambda *a, **k: {}; assert main.public_config(storage.load_config(), wait=False)["config_bad"] == bads()[0]
storage.save_config({**storage.load_config(), "claude_model": "opus"}); keep = open(C, "rb").read(); real_load, real_sleep = storage._load_json, time.sleep
def locked(path): raise PermissionError(13, "被占用")
storage._load_json, storage.time.sleep = locked, lambda s: None; c = storage.load_config(); storage._load_json, storage.time.sleep = real_load, real_sleep; c["reply_words"] = 111
try: storage.save_config(c); raise SystemExit("FAIL 蓋掉了")
except ValueError as x: assert "沒有儲存" in str(x)
assert open(C, "rb").read() == keep and storage.load_config()["claude_model"] == "opus"
real_rep = os.replace   # 壞掉又改不了名：一樣不能蓋掉
def norep(a, b):
    if ".bad-" in b: raise PermissionError(13, "x")
    return real_rep(a, b)
put(b"{bad"); storage.os.replace, storage.time.sleep = norep, lambda s: None; c = storage.load_config()
try: storage.save_config(c); raise SystemExit("FAIL 蓋掉了")
except ValueError: pass
storage.os.replace, storage.time.sleep = real_rep, real_sleep; assert open(C, "rb").read() == b"{bad"; os.remove(C); storage.save_config(storage.load_config()); print("PASS broken settings never overwritten")

# 身份：討論用使用者選的，寫程式和審查用固定的；自訂身份很長時，不能在每則發言後面都貼一次
hook[0] = None; left.update(claude=90, gpt=90, gemini=90); log.clear(); LONG = "有二十年經驗、對每個細節都很挑剔的系統分析師兼資料庫專家"
i = e.start(U, "題目", "", [{"ai": "gpt", "role": "senior"}, {"ai": "gemini", "role": "devil"}, {"ai": "grok", "role": "custom", "custom": LONG}], {"clarify": False, "max_rounds": 2, "quota_mode": "tokens"}); wait(i); talk = {a: x for ph, a, x in log if ph == "debate"}
assert "「資深工程師」" in talk["gpt"] and "「魔鬼代言人」" in talk["gemini"] and LONG in talk["grok"] and LONG not in talk["gpt"]
log.clear(); e.start_coding(U, i, tempfile.mkdtemp(), "gpt", 1, 300000); wait(i); who = lambda ph: [x.split("其他參與者")[0] for p_, a, x in log if p_ == ph]
assert len(who("review")) == 2 and all("「審查員」" in x and "魔鬼" not in x and LONG not in x for x in who("review")) and all("「寫程式的人」" in x for x in who("write")), who("review")
s = e.Session.from_data(U, storage.load_debate("local", i), storage.load_config()); assert s.label("gemini") == "Gemini（魔鬼代言人）"; print("PASS roles for talking, fixed roles for coding")
