import guard.sitecustomize  # noqa  單獨執行時也不碰真正的紀錄
import sys, time, hashlib, os, shutil, tempfile, threading, subprocess
sys.path.insert(0, r"C:\claude\AI討論\app")
import engine, providers, storage

ok = True
def check(name, cond, info=""):
    global ok
    ok &= bool(cond); print(("PASS " if cond else "FAIL ") + name, "" if cond else info)

# 1. 停止會立刻結束真的子程式
ev = threading.Event()
threading.Timer(1.0, ev.set).start()
t0 = time.time()
try:
    providers._exec([sys.executable, "-c", "import time; time.sleep(60)"], ev, 120)
    check("cancel raises", False)
except providers.Cancelled:
    check("cancel kills process fast", time.time() - t0 < 8, time.time() - t0)
r = providers._exec([sys.executable, "-c", "import sys; print(sys.stdin.read().upper())"], ev.__class__(), 30, input="abc")
check("_exec passes stdin/stdout", r.stdout.strip() == "ABC" and r.returncode == 0, r)

hook = {}
providers.quota_left = lambda *a, **k: None   # 不讀真實帳號的額度
def fake(agent, system, prompt, cfg, **kw):
    if "釐清需求" in system:
        return {"text": '```json\n{"simple": true, "questions": []}\n```', "in": 1, "out": 1, "cost": 0}
    if "討論出答案" in system:
        return {"text": 'x\n```json\n{"stance":"agree","proposal":"p"}\n```', "in": 1, "out": 1, "cost": 0}
    if "會議書記" in system:
        return {"text": "p\n需要寫程式：是", "in": 1, "out": 1, "cost": 0}
    if "實際修改專案程式碼" in system:
        hook["prompts"] = hook.get("prompts", []) + [prompt]
        if hook.get("during_write"):
            f = hook.pop("during_write"); f(kw)
        return {"text": f"<<<FILE ai.py>>>\nx = {len(hook['prompts'])}\n<<<END>>>\nok", "in": 1, "out": 1, "cost": 0}
    if "程式碼審查" in system:
        if hook.get("during_review"):
            f = hook.pop("during_review"); f(kw)
        return {"text": '```json\n{"approve": true, "issues": []}\n```', "in": 1, "out": 1, "cost": 0}
    return {"text": "?", "in": 1, "out": 1, "cost": 0}
providers.call = fake
providers.configured = lambda a, c: True
user = {"sub": "pausetest", "email": "", "name": "T", "picture": ""}
def wait(sid):
    while (sid in engine._running or sid in engine._settling): time.sleep(0.05)
    return storage.load_debate("pausetest", sid)
def new_session(folder, files=None):
    sid = engine.start(user, "x", folder, [{"ai": "gpt"}, {"ai": "gemini"}], {"clarify": True, "files": files or []})
    wait(sid); return sid
def W(folder, rel, text):
    p = os.path.join(folder, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write(text)
def R(folder, rel):
    return open(os.path.join(folder, rel), encoding="utf-8").read()

# 2. 審查中途在外面改了檔案 → 暫停；重新讀取 → 繼續
folder = tempfile.mkdtemp()
W(folder, "mine.py", "a = 1\n")
sid = new_session(folder)
hook["during_review"] = lambda kw: W(folder, "mine.py", "a = 2  # user\n")
# 第一次審查前就會檢查；讓外部修改發生在 write 時（write 之後 mark_expected 會吸收），所以改成在審查 AI 呼叫時改檔，第二位審查前會被抓到
engine.start_coding(user, sid, folder, "gpt", 2, 50000); d = wait(sid)
check("outside change → paused", d["code"]["status"] == "paused" and d["code"]["pause"]["reason"] == "outside", d["code"].get("status"))
check("pause lists the file", d["code"]["pause"]["files"] == ["mine.py"], d["code"].get("pause"))
check("stage code_done, not error", d["stage"] == "code_done" and not d.get("error"), d.get("error"))
try:
    engine.resume(user, sid); d = wait(sid)
    resumed_without_reload = True
except ValueError:
    resumed_without_reload = False
# resume 會自動先重新讀取（併入備份）→ 能繼續
check("resume works (auto-reload)", resumed_without_reload and d["code"]["status"] == "approved", d["code"].get("status"))
check("user edit kept after resume", R(folder, "mine.py") == "a = 2  # user\n")
engine.revert(user, sid)
check("revert removes AI file but keeps user edit", not os.path.exists(os.path.join(folder, "ai.py")) and R(folder, "mine.py") == "a = 2  # user\n")
shutil.rmtree(folder, ignore_errors=True)

# 3. 寫程式途中資料夾被移走 → 暫停（不在原位置重建）；指定新位置 → 繼續
folder = tempfile.mkdtemp(); moved = folder + "_moved"
W(folder, "mine.py", "a = 1\n")
sid = new_session(folder)
hook["during_write"] = lambda kw: os.rename(folder, moved)
engine.start_coding(user, sid, folder, "gpt", 1, 50000); d = wait(sid)
check("folder moved → paused missing", d["code"]["status"] == "paused" and d["code"]["pause"]["reason"] == "missing", d["code"])
check("old folder NOT recreated", not os.path.exists(folder))
check("AI output not written to moved folder", not os.path.exists(os.path.join(moved, "ai.py")))
try:
    engine.resume(user, sid); check("resume refused while missing", False)
except ValueError as e:
    check("resume refused while missing", "找不到專案資料夾" in str(e), e)
engine.reload_files(user, sid, moved); d = storage.load_debate("pausetest", sid)
check("reload with new folder → stopped, ready", d["code"]["status"] == "stopped" and d["code"]["folder"] == moved and not d["code"].get("pause"), d["code"])
engine.resume(user, sid); d = wait(sid)
check("resume in new folder writes there", d["code"]["status"] == "approved" and os.path.exists(os.path.join(moved, "ai.py")), d["code"].get("status"))
engine.revert(user, sid)
check("revert works in new folder", not os.path.exists(os.path.join(moved, "ai.py")) and R(moved, "mine.py") == "a = 1\n")
shutil.rmtree(moved, ignore_errors=True)

# 3b. 做完以後上層資料夾改名：選一次新位置，其他紀錄（不同階段、不同子資料夾）一起改好；選錯的擋下來
top = tempfile.mkdtemp(); folder, other = os.path.join(top, "old", "site"), os.path.join(top, "old", "notes"); W(folder, "mine.py", "a = 1\n"); W(other, "n.txt", "n"); W(os.path.join(top, "bad"), "z.py", "z = 1\n")
sid = new_session(folder); engine.start_coding(user, sid, folder, "gpt", 1, 50000); d = wait(sid)
same, near, far = new_session(folder), new_session(other), new_session(os.path.join(top, "bad"))
kept = engine._data_file("pausetest", folder); os.makedirs(os.path.dirname(kept), exist_ok=True); W(os.path.dirname(kept), os.path.basename(kept), "{}")
check("nothing missing yet", not engine.gone(d) and not engine.gone(storage.load_debate("pausetest", near)))
os.rename(os.path.join(top, "old"), os.path.join(top, "new")); new = os.path.join(top, "new", "site")
check("missing folder is noticed", engine.gone(d) == folder, engine.gone(d))
for wrong, why in ((os.path.join(top, "bad"), "對不上"), (os.path.join(top, "none"), "找不到")):
    try:
        engine.reload_files(user, sid, wrong); check("wrong folder refused", False)
    except ValueError as e:
        check("wrong folder refused, nothing changed", why in str(e) and storage.load_debate("pausetest", sid)["code"]["folder"] == folder, e)
engine.reload_files(user, sid, new); got = {x: storage.load_debate("pausetest", x) for x in (sid, same, near, far)}
check("this one moved, still done", got[sid]["code"]["folder"] == got[sid]["folder"] == new and got[sid]["code"]["status"] == d["code"]["status"] and not engine.gone(got[sid]), got[sid]["code"])
check("others follow, unrelated kept", got[same]["folder"] == new and got[near]["folder"] == os.path.join(top, "new", "notes") and got[far]["folder"] == os.path.join(top, "bad"), {k: v["folder"] for k, v in got.items()})
check("says how many", any("另外 2 筆" in m["body"] for m in got[sid]["messages"]), [m["body"] for m in got[sid]["messages"]][-3:])
check("collected data follows", os.path.isfile(engine._data_file("pausetest", new)))
engine.revert(user, sid); check("revert works after the move", not os.path.exists(os.path.join(new, "ai.py")))
os.rename(os.path.join(top, "new"), os.path.join(top, "again")); engine.reload_files(user, near, os.path.join(top, "again", "notes"))   # 還沒寫程式的也能改
check("works before coding too", storage.load_debate("pausetest", near)["folder"].endswith(os.path.join("again", "notes")) and storage.load_debate("pausetest", sid)["code"]["folder"] == os.path.join(top, "again", "site"))
shutil.rmtree(top, ignore_errors=True)

# 4. 附加檔跟資料夾裡的不一樣 → 停止；重新讀取後才開始
folder = tempfile.mkdtemp()
W(folder, os.path.join("sub", "page.html"), "<p>new version</p>\n")
sid = new_session(folder, [{"name": "page.html", "content": "<p>old version</p>\n"}])
try:
    engine.start_coding(user, sid, folder, "gpt", 1, 50000); check("mismatch raises", False)
except engine.MismatchError as e:
    check("mismatch raises with file", e.files == [{"name": "page.html", "path": os.path.join("sub", "page.html")}], e.files)
d = storage.load_debate("pausetest", sid)
check("nothing started after mismatch", d["stage"] == "done" and not d.get("code"))
engine.start_coding(user, sid, folder, "gpt", 1, 50000, reload=True); d = wait(sid)
check("reload=True uses folder version", d["files"][0]["content"].replace("\r\n", "\n") == "<p>new version</p>\n" and d["files"][0].get("in_folder") == os.path.join("sub", "page.html"), d["files"])
check("writer prompt shows current folder version", "new version" in hook["prompts"][-1] and "old version" not in hook["prompts"][-1])
same = new_session(folder, [{"name": "page.html", "content": "<p>new version</p>\r\n"}])
engine.start_coding(user, same, folder, "gpt", 1, 50000); d = wait(same)
check("same content (CRLF) → no mismatch", d["code"]["status"] == "approved", d["code"].get("status"))
shutil.rmtree(folder, ignore_errors=True)

# 5. 寫程式中按停止 → 已停止，可以重新讀取 → 繼續
folder = tempfile.mkdtemp()
W(folder, "mine.py", "a = 1\n")
sid = new_session(folder)
def stop_now(kw):
    kw["cancel"].set()
    W(folder, "mine.py", "a = 9  # edited while stopped\n")
    raise providers.Cancelled("已停止")
hook["during_write"] = stop_now
engine.start_coding(user, sid, folder, "gpt", 1, 50000); d = wait(sid)
check("stop → stopped", d["code"]["status"] == "stopped" and not d.get("error"), (d["code"].get("status"), d.get("error")))
check("stopped note shown", any("已停止寫程式" in (m.get("body") or "") for m in d["messages"]))
engine.reload_files(user, sid); d = storage.load_debate("pausetest", sid)
check("reload after stop notes nothing outside? (file edited before expect)", "重新讀取" in d["messages"][-1]["body"], d["messages"][-1]["body"])
engine.resume(user, sid); d = wait(sid)
check("resume after stop finishes", d["code"]["status"] == "approved", d["code"].get("status"))
check("user's edit survived", R(folder, "mine.py") == "a = 9  # edited while stopped\n")
shutil.rmtree(folder, ignore_errors=True)

# 6. ChatGPT 寫的時候外面改了檔案 → 輸出不寫入
folder = tempfile.mkdtemp()
W(folder, "ai.py", "orig\n")
sid = new_session(folder)
hook["during_write"] = lambda kw: W(folder, "ai.py", "user typed this\n")
engine.start_coding(user, sid, folder, "gpt", 1, 50000); d = wait(sid)
check("gpt output not applied over outside edit", R(folder, "ai.py") == "user typed this\n" and d["code"]["status"] == "paused", (R(folder, "ai.py"), d["code"].get("status")))
shutil.rmtree(folder, ignore_errors=True)

# 7. 最後一步才按暫停：沒有下一步可以停，要告訴使用者，不能悄悄結束又留著「暫停」
folder = tempfile.mkdtemp(); W(folder, "mine.py", "a = 1\n"); sid = new_session(folder)
hook["during_review"] = lambda kw: engine.pause(sid, True)
engine.start_coding(user, sid, folder, "gpt", 1, 50000); d = wait(sid)
check("pause on the last step is explained", d["code"]["status"] == "approved" and not d["paused"] and any("已經是最後一步" in m["body"] for m in d["messages"]), (d["code"]["status"], d["paused"]))
shutil.rmtree(folder, ignore_errors=True)

shutil.rmtree(os.path.join(storage.APP_DIR, "users", hashlib.sha256(b"pausetest").hexdigest()[:16]), ignore_errors=True)
print("ALL OK" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
