"""寫程式途中 App 被強制關掉、比對紀錄被鎖住或壞掉：還原不能蓋掉使用者的修改，也不能說謊。用假 AI，不花額度。"""
import ctypes, json, os, subprocess, sys, tempfile, threading, time
T = os.environ.get("KILL_T") or tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"], exist_ok=True)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import devmode, engine as e, providers as p, rsi, storage
assert storage.APP_DIR.startswith(T)
p.configured = lambda *a: True; p.quota_left = lambda *a, **k: None
U, F = {"sub": "k", "email": "", "name": "T", "picture": ""}, os.path.join(T, "proj")
R = lambda t: {"text": t, "in": 10, "out": 1, "cost": 0}
BLOCKS = "<<<FILE a.py>>>\nx = 'AI'\n<<<END>>>\n<<<FILE b.py>>>\ny = 'AI'\n<<<END>>>\n"
write = lambda cwd: BLOCKS


def fake(ai, system, prompt, cfg, **k):
    if "會議書記" in system: return R("【答案】\n改\n需要寫程式：是")
    if "程式碼審查" in system: return R('好\n```json\n{"approve": true, "issues": []}\n```')
    if "實際修改專案程式碼" in system: return R(write(k.get("cwd")))
    return R('x\n```json\n{"stance":"agree","proposal":"p"}\n```')


def put(n, t):
    with open(os.path.join(F, n), "w", encoding="utf-8", newline="") as f: f.write(t)


def get(n):
    with open(os.path.join(F, n), encoding="utf-8") as f: return f.read()


def code(writer="gpt"):
    wait = lambda i: [time.sleep(.02) for _ in iter(lambda: i in e._running or i in e._settling, False)]
    os.makedirs(F, exist_ok=True); put("a.py", "x = 0\n"); put("b.py", "y = 0\n")
    i = e.start(U, "改", F, [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": False, "max_rounds": 2, "quota_mode": "tokens"}); wait(i)
    with open(os.path.join(T, "sid"), "w") as f: f.write(i)
    e.start_coding(U, i, F, writer, 1, 250000); wait(i); return i


def revert(i):
    try: e.revert(U, i); return "好"
    except ValueError as x: return str(x)


finger = lambda i, ext=".expect.json": os.path.join(os.path.dirname(storage.user_dir("k")), "snapshots", i + ext)
said = lambda i: storage.load_debate("k", i)["messages"][-1]["body"]
p.call = fake; mode = sys.argv[1] if len(sys.argv) > 1 else ""
if mode == "first":     # 第一個檔案寫完、第二個還沒寫，App 就被關掉
    real = e._put_file; e._put_file = lambda f, d: (real(f, d), os._exit(9)); code()
elif mode == "marked":  # 指紋記好了，紀錄還沒存
    real = e.Session.mark_expected; e.Session.mark_expected = lambda s, fp=None: (real(s, fp), s.data["code"].get("writing") and os._exit(9)); code()
elif mode == "claude":  # Claude 剛改完檔案，每 4 秒一次的比對還沒做
    write = lambda cwd: (put("a.py", "x = 'AI'\n"), os._exit(9)); code("claude")
elif mode == "rsi":     # 安裝 RSI 的改進，換到一半
    devmode.is_on = lambda: True; devmode.source_dir = lambda: F; os.makedirs(F); os.makedirs(rsi.GOOD)
    for n in ("a.py", "b.py"):
        put(n, "old")
        with open(os.path.join(rsi.GOOD, n), "w") as f: f.write("new")
    rsi._load(); rsi.S.update(files=["a.py", "b.py"], base=rsi._hashes(F), good=rsi._stamp(rsi._hashes(rsi.GOOD)))
    real = rsi._put_bytes; rsi._put_bytes = lambda p, d: (real(p, d), os._exit(9)); rsi.apply()
if mode: raise SystemExit("應該已經結束了")

for mode in ("first", "marked", "claude", "rsi"):
    t = tempfile.mkdtemp(); r = subprocess.run([sys.executable, __file__, mode], env={**os.environ, "KILL_T": t}, capture_output=True, timeout=60); assert r.returncode == 9, (mode, r.stderr.decode("utf-8", "replace")[-800:])
    F = os.path.join(t, "proj")
    if mode == "rsi":
        rsi.STATE_PATH = os.path.join(t, "ad", os.path.relpath(rsi.STATE_PATH, os.environ["APPDATA"])); devmode.source_dir = lambda: F
        end = rsi.status()["end"]; assert (get("a.py"), get("b.py")) == ("new", "old") and "新舊混在一起" in end and "self_backups" in end and not rsi.S["files"], end
        rsi.S.clear(); open(rsi.STATE_PATH, "w").write("{壞"); assert "壞了" in rsi.status()["end"]
        continue
    with open(os.path.join(t, "sid")) as f: i = f.read()
    here = storage.user_dir("k"); there = os.path.join(t, "ad", os.path.relpath(here, os.environ["APPDATA"]))
    import shutil; shutil.copytree(os.path.dirname(there), os.path.dirname(here), dirs_exist_ok=True)
    d = e.heal(U, storage.load_debate("k", i)); assert d["stage"] == "code_done"
    assert d["code"]["writing"]   # 畫面靠這個讓「還原」可以按
    if mode != "marked":   # 指紋已經記好的，確定是 AI 改的，不用再問
        msg = revert(i); assert "還沒有還原" in msg and "a.py" in msg and get("a.py") == "x = 'AI'\n", (mode, msg)
    assert revert(i) == "好" and get("a.py") == "x = 0\n" and get("b.py") == "y = 0\n" and "已還原所有程式變更" in said(i), (mode, said(i))
print("PASS killed while writing")

# 比對紀錄被別的程式鎖住：等一下就好；一直鎖著就說清楚，什麼都不動
F = os.path.join(T, "proj"); K = ctypes.windll.kernel32; K.CreateFileW.restype = ctypes.c_void_p
lock = lambda x: K.CreateFileW(x, 0x80000000, 0, None, 3, 0, None)
for secs in (.5, 9):
    i = code(); put("b.py", "y = '我改的'\n"); h = ctypes.c_void_p(lock(finger(i))); t = threading.Timer(secs, K.CloseHandle, (h,)); t.start(); msg = revert(i)
    if secs == 9: assert "稍後再試" in msg and get("a.py") == "x = 'AI'\n", msg; t.cancel(); K.CloseHandle(h); assert revert(i) == "好"
    else: assert msg == "好", msg
    assert get("a.py") == "x = 0\n" and get("b.py") == "y = '我改的'\n" and "沒有完全還原" in said(i) and "b.py" in said(i), said(i)
print("PASS fingerprint file locked")

# 比對紀錄壞了：分不出誰改的，先列出來；不在 AI 清單上的檔案一定不動
for bad in ("", '{"a.py": "1'):
    i = code(); put("b.py", "y = '我改的'\n"); put("mine.py", "我的\n"); open(finger(i), "w").write(bad)
    msg = revert(i); assert "a.py、b.py" in msg and "mine.py" not in msg and get("b.py") == "y = '我改的'\n", msg
    assert revert(i) == "好" and get("a.py") == "x = 0\n" and get("b.py") == "y = 0\n" and get("mine.py") == "我的\n"; os.remove(os.path.join(F, "mine.py"))
i = code(); open(finger(i, ".json"), "w").write("{壞"); msg = revert(i); assert "沒辦法還原" in msg and get("a.py") == "x = 'AI'\n" and "已還原" not in said(i), (msg, said(i))
print("PASS damaged records")

# 硬碟滿了：AI 寫的檔案進去了，比對紀錄存不進去
real = e._write_json; e._write_json = lambda path, *a, **k: (_ for _ in ()).throw(OSError(28, "No space")) if path.endswith(".expect.json") and get("a.py") == "x = 'AI'\n" else real(path, *a, **k)
i = code(); e._write_json = real; assert storage.load_debate("k", i)["code"]["status"] == "error" and "還沒有還原" in revert(i) and revert(i) == "好" and get("a.py") == "x = 0\n" and get("b.py") == "y = 0\n"
print("PASS disk full\nALL OK")
