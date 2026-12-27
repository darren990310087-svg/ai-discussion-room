import os, sys, tempfile, time, shutil, json
TMP = tempfile.mkdtemp(prefix="feat_")
os.environ["APPDATA"] = os.path.join(TMP, "appdata")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import storage, providers, engine, devmode

ok = True
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name, "" if cond else extra)
    ok = ok and bool(cond)

check("test uses temp APPDATA", storage.APP_DIR.startswith(TMP), storage.APP_DIR)
check("agy auto-update off for App's agy", os.environ.get("AGY_CLI_DISABLE_AUTO_UPDATE") == "1")

# ---------- 無限討論 ----------
seen_sys = []
def make_fake(script):
    """script(agent, rnd_idx, refining) -> (stance, proposal, new)"""
    count = {}
    def fake(agent, system, prompt, cfg, **kw):
        seen_sys.append(system)
        if "會議書記" in system:
            return {"text": "最終答案\n需要寫程式：否", "in": 1, "out": 1, "cost": 0}
        if "釐清需求" in system:
            return {"text": '```json\n{"simple": true, "questions": []}\n```', "in": 1, "out": 1, "cost": 0}
        count[agent] = count.get(agent, 0) + 1
        refining = "精進答案" in system
        st, prop, new = script(agent, count[agent], refining)
        j = {"stance": st, "proposal": prop}
        if refining:
            j["new"] = new
        return {"text": f"{agent} 發言\n```json\n{json.dumps(j, ensure_ascii=False)}\n```", "in": 1, "out": 1, "cost": 0}
    return fake

providers.configured = lambda a, c, *x: True; providers.quota_left = lambda *a, **k: None   # 不讀真實帳號的額度
user = {"sub": "feattest", "email": "", "name": "T", "picture": ""}
parts = [{"ai": "claude"}, {"ai": "gpt"}]

def run(script, opts):
    providers.call = make_fake(script)
    sid = engine.start(user, "題目", "", parts, dict({"clarify": False, "max_rounds": 1}, **opts))
    while (sid in engine._running or sid in engine._settling): time.sleep(0.02)
    return storage.load_debate("feattest", sid)

# 1) 無限討論：共識後繼續精進，只有額度到上限才停（max_rounds=1 不影響）
def tok_fake(agent, system, prompt, cfg, **kw):
    seen_sys.append(system)
    if "會議書記" in system:
        return {"text": "最終答案\n需要寫程式：否", "in": 1, "out": 1, "cost": 0}
    return {"text": f'{agent}\n```json\n{{"stance":"agree","proposal":"共同方案"}}\n```', "in": 1500, "out": 500, "cost": 0}
providers.call = tok_fake
tp = [{"ai": "claude", "cap_tok": 9000}, {"ai": "gpt", "cap_tok": 9000}]
sid = engine.start(user, "題目", "", tp, {"clarify": False, "max_rounds": 1, "endless": True, "quota_mode": "tokens"})
while (sid in engine._running or sid in engine._settling): time.sleep(0.02)
d = storage.load_debate("feattest", sid)
rounds = max(m["round"] for m in d["messages"] if m["kind"] == "debate")
check("endless ignores max_rounds", rounds > 1, rounds)
check("endless keeps going after consensus until quota", d["status"] == "limit" and d.get("refining"), (d["status"], d.get("refining")))
check("refining note says stop/quota only", any("直到你按停止、或 AI 額度到上限" in m.get("body", "") for m in d["messages"]))
check("no stall setting stored", "stall" not in (d.get("endless") or {}) and "stall" not in d)

# 2) 無限討論：按停止就停
def slow_fake(agent, system, prompt, cfg, **kw):
    time.sleep(0.05)
    if "會議書記" in system:
        return {"text": "最終答案\n需要寫程式：否", "in": 1, "out": 1, "cost": 0}
    return {"text": f'{agent}\n```json\n{{"stance":"disagree","proposal":"方案 {time.time()}"}}\n```', "in": 1, "out": 1, "cost": 0}
providers.call = slow_fake
sid = engine.start(user, "題目", "", parts, {"clarify": False, "max_rounds": 1, "endless": True, "quota_mode": "tokens"})
t0 = time.time()
while time.time() - t0 < 20 and len([m for m in (engine.live(sid) or {}).get("messages", []) if m["kind"] == "debate"]) < 8:
    time.sleep(0.05)
engine.stop(sid)
t0 = time.time()
while (sid in engine._running or sid in engine._settling) and time.time() - t0 < 10: time.sleep(0.02)
d = storage.load_debate("feattest", sid)
if not any(m["kind"] == "debate" for m in d["messages"]):
    print("DEBUG", d["status"], d.get("error"), d.get("phase"), [m.get("body", "")[:80] for m in d["messages"]])
check("endless stops on stop button", d["status"] == "stopped" and max(m["round"] for m in d["messages"] if m["kind"] == "debate") > 2, d["status"])

# 3) 一般模式照舊：max_rounds=1 → 1 輪就停
d = run(lambda a, n, r: ("disagree", f"{a} 方案 {n}", True), {})
check("normal mode still capped", max(m["round"] for m in d["messages"] if m["kind"] == "debate") == 1 and d["status"] == "limit", d["status"])
check("prefs keep endless, drop stall", storage.clean_prefs({"endless": True, "stall": 3}) == {"sel": {}, "endless": True})
# 3) 一般模式照舊：max_rounds=1 → 1 輪就停

# ---------- 規則檔 ----------
proj = os.path.join(TMP, "proj"); os.makedirs(proj)
open(os.path.join(proj, "CLAUDE.md"), "w", encoding="utf-8").write("# 規則\n一律使用 snake_case 命名。")
seen_sys.clear()
providers.call = make_fake(lambda a, n, r: ("agree", "同意方案", True))
sid = engine.start(user, "題目", proj, parts, {"clarify": False, "max_rounds": 2})
while (sid in engine._running or sid in engine._settling): time.sleep(0.02)
d = storage.load_debate("feattest", sid)
check("CLAUDE.md auto-loaded from folder", d["rules"] and d["rules"]["auto"] and "snake_case" in d["rules"]["content"])
check("rules in every AI system prompt", seen_sys and all("snake_case" in s for s in seen_sys if "會議書記" not in s))
check("rules note shown", any("📏" in m.get("body", "") for m in d["messages"]))
other = os.path.join(TMP, "my_rules.md"); open(other, "w", encoding="utf-8").write("回答一定要附範例。")
r = engine.load_rules(proj, [other])
check("standing rules + folder rules both used", r and "附範例" in r["content"] and "snake_case" in r["content"] and not r["auto"])
binf = os.path.join(TMP, "x.bin"); open(binf, "wb").write(b"\x00\x01" * 100)
r = engine.load_rules("", [binf]); check("binary rules skipped", r["missing"] == "x.bin" and not r["content"])
check("no folder, no rules", engine.load_rules("") is None)

# ---------- 開發者模式 ----------
import hashlib; devmode._HASH = hashlib.pbkdf2_hmac("sha256", b"test-pass", devmode._SALT, devmode._ITER)
check("dev off by default", not devmode.is_on())
check("wrong password", devmode.unlock("123456") is False)
check("right password", devmode.unlock("test-pass") is True and devmode.is_on())
devmode.lock()
for _ in range(5):
    devmode.unlock("x")
try:
    devmode.unlock("test-pass"); check("locked after 5 wrong", False)
except ValueError as e:
    check("locked after 5 wrong", "太多次" in str(e))
devmode._fails.clear()
check("password not stored in plain text", "test-pass" not in open(devmode.__file__, encoding="utf-8").read())
root = devmode.project_root()
check("finds project root", root and os.path.isfile(os.path.join(root, "build.ps1")), root)
check("is_app_source", devmode.is_app_source(devmode.source_dir()) and devmode.is_app_source(root) and not devmode.is_app_source(proj))

good = os.path.join(TMP, "good"); os.makedirs(os.path.join(good, "ui"))
open(os.path.join(good, "a.py"), "w").write("def f():\n    return 1\n")
open(os.path.join(good, "ui", "x.js"), "w").write("function g(){ return 2 }\n")
check("self_test passes good code", devmode.self_test(good) == [], devmode.self_test(good))
open(os.path.join(good, "b.py"), "w").write("def f(:\n    pass\n")
p = devmode.self_test(good)
check("self_test catches python syntax error", any("b.py" in x for x in p), p)
os.remove(os.path.join(good, "b.py"))
open(os.path.join(good, "c.py"), "w").write("def h():\n    return undefined_thing\n")
p = devmode.self_test(good)
check("self_test catches undefined name", any("undefined_thing" in x for x in p) or not os.path.isdir(os.path.join(root, ".venv")), p)   # RSI 的副本沒有 .venv：這一項由 RSI 自己先檢查
os.remove(os.path.join(good, "c.py"))
open(os.path.join(good, "ui", "y.js"), "w").write("function g( { return 2 }\n")
p = devmode.self_test(good)
check("self_test catches JS syntax error", any("y.js" in x for x in p), p)
z = devmode.backup(good)
check("backup zip created in App data", os.path.isfile(z) and z.startswith(storage.APP_DIR))

# 開發者模式沒開：不能讓 AI 改 App 本身
providers.call = make_fake(lambda a, n, r: ("agree", "同意方案", True))
sid = engine.start(user, "改 App", "", parts, {"clarify": False, "max_rounds": 2})
while (sid in engine._running or sid in engine._settling): time.sleep(0.02)
try:
    engine.start_coding(user, sid, devmode.source_dir(), "claude", 1, 50000); check("self-edit blocked without dev", False)
except ValueError as e:
    check("self-edit blocked without dev", "開發者模式" in str(e), e)

# ---------- App 內登入視窗 ----------
real_cmd = providers._login_cmd
providers._login_cmd = lambda a, m, c: ("Write-Host '請打開 https://example.com/login?code=AB12 登入';"
                                        "$l=[Console]::In.ReadLine(); Write-Host ('收到：'+$l)")
providers.login_start("grok", "login", {})
t = time.time()
while time.time() - t < 20 and not providers.login_poll("grok")["urls"]:
    time.sleep(0.2)
r = providers.login_poll("grok")
check("login window shows output + url", r["urls"] == ["https://example.com/login?code=AB12"] and not r["done"], r)
providers.login_input("grok", "XYZ")
t = time.time()
while time.time() - t < 20 and not providers.login_poll("grok")["done"]:
    time.sleep(0.2)
r = providers.login_poll("grok")
check("login input reaches program, finishes", r["done"] and any("收到：XYZ" in l for l in r["lines"]) and r["rc"] == 0, r)
check("since paging", providers.login_poll("grok", since=r["total"])["lines"] == [])
providers._login_cmd = lambda a, m, c: "Start-Sleep 30"
providers.login_start("gpt", "login", {})
time.sleep(1)
providers.kill_all()
time.sleep(1.5)
check("kill_all ends waiting login", providers._jobs["gpt"]["proc"].poll() is not None)
providers._login_cmd = real_cmd

shutil.rmtree(TMP, ignore_errors=True)
print("ALL OK" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
