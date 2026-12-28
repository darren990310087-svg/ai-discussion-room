"""會互相衝突的情況（完整審查找到的 7 個，都先重現過再修）。全部用假的 AI 和獨立資料。"""
import collections, os, subprocess, sys, tempfile, threading, time
if len(sys.argv) < 2: os.environ["APPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import storage, providers as p, engine as e, main, rsi, loginwin
shown = []; loginwin.app_window = lambda: 0; loginwin.bring_front = lambda w: shown.append(w)
if len(sys.argv) > 1:   # 另一份 App
    if sys.argv[1] == "window": loginwin.app_window = lambda: 77
    r = main.only_one(1500); print("結束" if r is None else "接手", shown, flush=True)
    if sys.argv[1] == "hold": sys.stdin.readline()
    os._exit(0)
def other(mode): return subprocess.Popen([sys.executable, os.path.abspath(__file__), mode], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
# 1 只能開一份：視窗還在 → 叫出來；視窗關了、背景還在 → 通知它重開視窗；它結束了 → 由新的接手
show = main.only_one(); assert show; q = other("window"); assert q.communicate(timeout=20)[0].strip() == "結束 [77]" and not main._signaled(show, 0)
q = other("x"); assert q.communicate(timeout=20)[0].strip() == "結束 []" and main._signaled(show, 0)
real, storage.APP_DIR = storage.APP_DIR, os.path.join(storage.APP_DIR, "另一份資料"); assert main.only_one(); storage.APP_DIR = real   # 資料不同就不算同一份
os.environ["APPDATA"] = tempfile.mkdtemp(); a = other("hold"); assert a.stdout.readline().startswith("接手"); b = other("x"); time.sleep(.6); a.kill(); assert b.communicate(timeout=20)[0].startswith("接手"); r = main.reopen   # (要求的時間, 最後回報, 現在, Chrome 結束了沒)
assert r(100, 80, 100, True) is True and r(100, 98, 101, True) is None and r(100, 98, 105, True) is True   # 視窗關了：等到確定沒有回報才開
assert r(100, 98, 105, False) is None and r(100, 98, 111, False) is True   # Chrome 還在收尾：不能丟掉要求
assert r(100, 102, 103, False) is False and r(100, 120, 101, True) is False   # 還在回報、或正在開
print("PASS 1 only one app")

U = {"sub": "local", "email": "", "name": "t", "picture": ""}; p.configured = lambda *a, **k: True; p.quota_left = lambda *a, **k: 90; slow, calls = [0.0], collections.Counter()
def fake(ai, system, prompt, cfg, **k):
    ph = "final" if "會議書記" in system else "again" if "判斷清楚" in system or "關鍵項目" in system else "write" if "實際修改" in system else "review" if "程式碼審查" in system else "debate"; calls[ph] += 1; time.sleep(slow[0])
    b = {"final": "結論\n需要寫程式：是", "write": "<<<FILE a.py>>>\nx = %f\n<<<END>>>\n好" % time.time(), "review": '```json\n{"approve":true,"issues":[]}\n```'}.get(ph) or '論點\n```json\n{"stance":"disagree","proposal":"%s"}\n```' % os.urandom(9).hex()
    return {"text": b, "in": 1, "out": 1, "cost": 0}
p.call = fake; AI2 = [{"ai": "gpt"}, {"ai": "gemini"}]
def wait(i):
    t = time.time() + 20
    while (i in e._running or i in e._settling) and time.time() < t: time.sleep(.01)
    return storage.load_debate("local", i)
new = lambda: e.start(U, "題目", "", AI2, {"clarify": False, "max_rounds": 1, "quota_mode": "tokens"})
def both(*fs):
    r = []
    def run(f):
        try: f(); r.append("")
        except ValueError as x: r.append(str(x))
    ts = [threading.Thread(target=run, args=(f,)) for f in fs]; [t.start() for t in ts]; [t.join() for t in ts]; return sorted(r)
# 2 同一場同時按兩次：只跑一次
i = new(); wait(i); load = storage.load_debate; storage.load_debate = lambda *a: (load(*a), time.sleep(.2))[0]; calls.clear(); r = both(lambda: e.extend(U, i, {}, 1), lambda: e.extend(U, i, {}, 1)); storage.load_debate = load; wait(i); assert r[0] == "" and r[1] and calls["debate"] == 2, (r, calls)
e.extend(U, i, {}, 1); wait(i); assert not e._busy and not e._folders   # 之後還能再按
try: e.extend(U, "沒有這場", {}, 1); raise SystemExit("FAIL")
except ValueError: assert not e._busy
print("PASS 2 one action at a time")
# 3 兩場不能同時改同一個（或上下層）資料夾；寫完、停止、沒開始成功都會還
F = tempfile.mkdtemp(); sub = os.path.join(F, "sub"); os.makedirs(sub); open(os.path.join(F, "a.py"), "w").write("x = 0\n"); j, k = new(), new(); wait(j); wait(k); go = lambda d, f: (lambda: e.start_coding(U, d, f, "gpt", 1, 300000))
slow[0] = .3; r = both(go(i, F), go(j, F)); assert r[0] == "" and "正在改這個資料夾" in r[1], r
for f in (sub, F.upper(), F + os.sep):
    try: go(k, f)(); raise SystemExit("FAIL " + f)
    except ValueError as x: assert "正在改這個資料夾" in str(x)
other_dir = tempfile.mkdtemp(); go(k, other_dir)(); slow[0] = 0; ds = [wait(x) for x in (i, j, k)]; done = [d for d in ds[:2] if d.get("code")]; assert len(done) == 1 and done[0]["code"]["status"] == "approved" and ds[2]["code"]["status"] == "approved" and not e._folders, [d.get("code") for d in ds]
b = done[0]["id"]; e.revert(U, b); assert not e._folders and open(os.path.join(F, "a.py")).read() == "x = 0\n"; e.feedback(U, b, "再改"); wait(b)
last = j if b == i else i; go(last, F)(); assert wait(last)["code"]["status"] == "approved" and not e._folders; print("PASS 3 one writer per folder")
# 4 安裝中：按登入會擋下來，再按安裝就看原本的進度
p.find_cli = lambda *a: sys.executable; killed = []; p._kill_tree = lambda x: (killed.append(x), x.kill()); p._login_cmd = lambda *a: "Start-Sleep 6"; p.login_start("grok", "install", {}); job = p._jobs["grok"]
for f in (lambda: p.login_start("grok", "login", {}), lambda: p.open_login("grok", "login", {})):
    try: f(); raise SystemExit("FAIL")
    except p.ProviderError as x: assert "還在安裝" in str(x)
assert p.login_start("grok", "install", {}) and p._jobs["grok"] is job and not killed; job["proc"].kill(); job["proc"].wait(); assert p.login_start("grok", "login", {}) and p._jobs["grok"] is not job; p._jobs["grok"]["proc"].kill(); print("PASS 4 install not interrupted")
# 5、6 RSI 正在用的 AI 不能登出、討論不能刪；真的不見了也要說清楚
rsi._load(); rsi.S.update(on=True, sid="abc", totals={"gpt": 30}); out = []; p.logout = lambda ai, cfg: out.append(ai)
try: main.sign_out("gpt"); raise SystemExit("FAIL")
except ValueError as x: assert "RSI" in str(x)
main.sign_out("claude"); assert out == ["claude"] and rsi.using(sid="abc") and not rsi.using(sid="x"); rsi.S["on"] = False; assert not rsi.using(ai="gpt") and not rsi.using(sid="abc")
try: rsi._wait(U, "0" * 12); raise SystemExit("FAIL")
except RuntimeError as x: assert "被刪掉" in str(x)
print("PASS 5 6 rsi in use")
# 7 兩個設定同時改：都要留著
def slowset(k, v):
    def ch(c): time.sleep(.002); c[k] = v
    return lambda: storage.edit_config(ch)
for n in range(25):
    both(slowset("claude_model", f"m{n}"), slowset("rules_paths", [f"r{n}"])); c = storage.load_config(); assert c["claude_model"] == f"m{n}" and c["rules_paths"] == [f"r{n}"], n
print("PASS 7 settings not lost")
# RSI 找到並修好的（2026-12-22，套用前另外驗證過）：備份寫到一半當機，舊的備份要還在；刪除時正在排隊的存檔不能把它寫回來
import json
F = tempfile.mkdtemp(); open(os.path.join(F, "a.py"), "w").write("old\n"); s = e.Session(U, "t", F, AI2, {}, storage.load_config()); s.data["code"] = {"folder": F, "writer": "gpt", "changed": []}; snap = e.snapshot(F); e._write_json(s.snap_path(), snap, errors="surrogateescape", ensure_ascii=False); s.mark_expected(e._fp_of(snap)); fp = s.load_expected(); open(os.path.join(F, "a.py"), "a").write("outside\n"); real_dump = json.dump
def crash(o, f, **kw): f.write('{"a.py": "half'); f.flush(); raise SystemError("crash")
json.dump = crash
for do in (s.rebase_outside, s.mark_expected):
    try: do(); raise SystemExit("FAIL")
    except SystemError: pass
json.dump = real_dump; assert s.load_snap() == snap and s.load_expected() == fp
e._write_json(s.snap_path(), {"x": "\udce4中"}, errors="surrogateescape", ensure_ascii=False); assert s.load_snap() == {"x": "\udce4中"}; print("PASS backup survives a crash")
for n in range(10):
    s.deleted = False; s.data["id"] = f"{n:012x}"; s.save(); f = os.path.join(storage.user_dir("local"), s.data["id"] + ".json"); assert os.path.exists(f); storage._lock.acquire(); t = threading.Thread(target=s.save); t.start(); time.sleep(.003); s.deleted = True; os.remove(f); storage._lock.release(); t.join(); assert not os.path.exists(f), n
print("PASS deleted stays deleted")
# 寫專案檔到一半當機：原檔要完整；檔案被別的程式開著、唯讀、硬連結，都跟以前一樣；不留暫存檔
P = tempfile.mkdtemp(); f = os.path.join(P, "big.py"); put = lambda t: e.apply_file_blocks(P, "<<<FILE big.py>>>\n" + t + "<<<END>>>"); rd = lambda x=f: open(x, encoding="utf-8").read(); tmps = lambda: [x for x in os.listdir(P) if x.endswith(".tmp")]
open(f, "w").write("x = 1\n" * 1000); before = rd(); real_sync = os.fsync
def dead(fd): raise SystemError("crash")
os.fsync = dead
try: put("x = 2\n" * 1000); raise SystemExit("FAIL")
except SystemError: pass
os.fsync = real_sync; assert rd() == before and not tmps()
held = open(f, "rb"); assert put("x = 3\n" * 1000) == ["big.py"] and "x = 3" in rd() and not tmps(); held.close()
os.link(f, os.path.join(P, "same.py")); put("x = 4\n" * 1000); assert "x = 4" in rd(os.path.join(P, "same.py")) and "x = 4" in rd() and not tmps(); os.remove(os.path.join(P, "same.py"))
os.chmod(f, 0o444)
try: put("x = 5\n" * 1000); raise SystemExit("FAIL")
except PermissionError: assert "x = 4" in rd() and not tmps()
os.chmod(f, 0o666); assert put("x = 6\n" * 1000) == ["big.py"] and "x = 6" in rd() and not tmps() and not any(".arena-" in x for x in e.snapshot(P)); print("PASS project files written safely")
# 給 AI 看的說明檔：會送給每個 AI、不能太長，提到的名稱都還在程式裡（改名就要一起改說明）
import re
A = os.path.dirname(os.path.abspath(e.__file__)); doc = open(os.path.join(A, "AGENTS.md"), encoding="utf-8").read(); code = "".join(open(os.path.join(A, x), encoding="utf-8").read() for x in os.listdir(A) if x.endswith(".py")); names = set(re.findall(r"`([A-Za-z_]+)`", doc)) - {"app"}
assert len(doc) < 2500 and len(names) >= 14 and not [n for n in names if n not in code], (len(doc), [n for n in names if n not in code]); assert set(re.findall(r"`([a-z]+\.py)`", doc)) == {x for x in os.listdir(A) if x.endswith(".py")} and os.path.isfile(os.path.join(A, "ui", "app.js")); r = e.load_rules(A); assert r["name"] == "AGENTS.md" and "realpath" in r["content"] and not r["cut"] and "agents.md" in rsi.PROTECTED; print("PASS app guide is current")
# 暫停中關掉視窗：背景還有工作在等「繼續」，App 也要能結束
end = open(os.path.join(A, "main.py"), encoding="utf-8").read().split('if __name__ == "__main__":')[1]
stuck = "import os, threading\nfrom concurrent.futures import ThreadPoolExecutor\ndef main():\n    ThreadPoolExecutor(1).submit(threading.Event().wait)\nif True:" + end
assert subprocess.run([sys.executable, "-c", stuck], timeout=20).returncode == 0; print("PASS closes while paused"); sys.stdout.flush(); os._exit(0)
