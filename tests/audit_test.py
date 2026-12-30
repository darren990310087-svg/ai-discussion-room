"""2026-12-22 完整審查找到的問題：每一項都先在舊版重現過。"""
import guard.sitecustomize  # noqa  單獨執行時也不碰真正的紀錄
import os, subprocess, sys, tempfile, threading, time
sys.path.insert(0, os.environ.get("AUDIT_APP") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import devmode, engine as e, office, providers as p, storage, syntaxcheck
from unittest import mock
U, bad = {"sub": "local", "name": "t"}, []


def check(name, fn):
    try: fn(); print("PASS", name)
    except Exception as x: bad.append(name); print("FAIL", name, type(x).__name__, str(x)[:300])


def project(**files):
    d = tempfile.mkdtemp()
    for n, t in files.items():
        f = os.path.join(d, n.replace("__", "/")); os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w", encoding="utf-8").write(t)
    return d


def session(d, writer="gpt"):
    s = e.Session(U, "t", d, [{"ai": "claude"}, {"ai": "gpt"}], {}, storage.load_config())
    s.data["code"] = {"folder": d, "writer": writer, "changed": [], "used": 0, "review_rounds": 1, "status": "stopped"}; s.data["stage"] = "code_done"; s.data["status"] = "consensus"
    s.data["final"] = {"kind": "consensus", "text": "x", "unresolved": ""}
    snap = e.snapshot(d, fresh=True); e._write_json(s.snap_path(), snap, errors="surrogateescape", ensure_ascii=False); s.mark_expected(e._fp_of(snap)); s.save()
    return s


B = lambda n, t: f"<<<FILE {n}>>>\n{t}\n<<<END>>>\n"
rd = lambda d, n: open(os.path.join(d, n), encoding="utf-8").read()


def backup_covers():
    d = project(**{"data.csv": "1,2\n", ".env": "KEY=secret-old\n", ".gitignore": "a\n", "pic.svg": "<svg/>\n", "bin__cli.js": "old()\n"}); s = session(d)
    r = {"text": "改好了\n" + B("data.csv", "9") + B(".env", "KEY=secret-new") + B(".gitignore", "b") + B("pic.svg", "<svg>2</svg>") + B("bin/cli.js", "new()") + B(".vscode/tasks.json", "{}") + B(".github/x.yml", "a: 1"), "in": 1, "out": 1}
    with mock.patch.object(s, "ccall", lambda *a, **k: r): s.write_step("做")
    m = s.data["messages"][-1]; assert {x["path"] for x in m["changed"]} == {"data.csv", ".gitignore", "pic.svg"} and rd(d, ".env") == "KEY=secret-old\n", m["changed"]   # 可能有密碼的檔案不給改
    assert "secret" not in m["diff"] and rd(d, "bin/cli.js") == "old()\n" and not os.path.exists(os.path.join(d, ".vscode"))
    assert "bin/cli.js" in m["body"] and ".env" in m["body"] and ".vscode/tasks.json" in m["body"] and ".github\\x.yml" in m["body"], m["body"]
    e.revert(U, s.data["id"]); assert rd(d, ".env") == "KEY=secret-old\n" and rd(d, "data.csv") == "1,2\n" and rd(d, ".gitignore") == "a\n" and rd(d, "pic.svg") == "<svg/>\n"


def crash_while_claude_writes():
    d = project(**{"a.py": "old = 1\n", "b.py": "b = 1\n"}); s = session(d, "claude"); done = threading.Event(); done.wait = lambda t=None: threading.Event.wait(done, .05)
    open(os.path.join(d, "a.py"), "w").write("half = 1\n"); t = threading.Thread(target=s._watch_files, args=(done,)); t.start(); time.sleep(.6); done.set(); t.join()
    x = storage.load_debate("local", s.data["id"]); x["stage"] = "coding"; x["code"]["status"] = "running"; storage.save_debate("local", x)   # App 在這裡被強制關掉
    open(os.path.join(d, "b.py"), "w").write("mine = 1\n"); e.heal(U, x); e.revert(U, s.data["id"])
    assert rd(d, "a.py") == "old = 1\n" and rd(d, "b.py") == "mine = 1\n", (rd(d, "a.py"), rd(d, "b.py"))


def crash_resets_quota():
    x = session(project(**{"a.py": "1\n"})).data; x["stage"] = "coding"; x["quota"] = {"mode": "percent", "settled": False, "caps": {}, "start": {}, "now": {}, "used": {}}
    assert e.heal(U, x)["quota"].get("settled", True)


def old_reviews_not_reused():
    d = project(**{"a.py": "1\n"}); s = session(d); s.add(agent="claude", kind="review", approve=False, issues=["第 3 頁太長"], body=""); s.data["final"] = {"kind": "consensus", "text": "x", "unresolved": ""}; s.data["stage"] = "done"; s.save()
    with mock.patch.object(e.Session, "spawn", lambda *a: None): e.start_coding(U, s.data["id"], d, "gpt", 1, 50000)
    assert "第 3 頁" not in e._continue_task(e.live(s.data["id"]) or e._session(U, s.data["id"]), "停了")


def rebuild_never_deletes_app():
    root = project(**{"dist__ClaudeMuseArena__keep.txt": "x", "dist__ClaudeMuseArena__lock.txt": "x", "build.ps1": "exit 1"}); d = os.path.join(root, "dist", "ClaudeMuseArena")
    f = os.path.join(root, "r.ps1"); open(f, "w", encoding="utf-8-sig").write(devmode._REBUILD.format(root=root, log=os.path.join(root, "log.txt"), pid=999999, appdir=root))
    with open(os.path.join(d, "lock.txt")): subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", f], capture_output=True, timeout=90)
    assert os.path.isfile(os.path.join(d, "keep.txt")) and os.path.isfile(os.path.join(root, "rebuild_failed.flag"))


def limits():
    p._left_of("claude", [{"label": "5 小時內", "left": 80}, {"label": "每週", "left": 60}, {"label": "每週（Fable）", "left": 1}]); assert p.low_left["claude"] == 60
    assert [x["left"] for x in p._agy_limits("Gemini Models\tWeekly Limit Remaining\t56%\t2026-12-28T19:50:45Z\nOther Models\tWeekly Limit Remaining\t0%\t2026-12-28T19:50:45Z")] == [56]
    assert p._copilot_limits({"quotaSnapshots": {"chat": {"entitlementRequests": 9, "remainingPercentage": None}}}) == []


def env_login():
    with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "x"}), mock.patch.object(p, "find_cli", lambda *a: "FAKE"), mock.patch.object(p, "_copilot_rpc", lambda *a: [True]):
        p._left_cache["copilot"] = (time.time(), 5)
        try: p.logout("copilot", {}); assert 0
        except p.ProviderError as x: assert "GITHUB_TOKEN" in str(x), x
        assert "copilot" not in p._left_cache and p.env_login("copilot") and not p.env_login("claude")


def old_backups_still_work():
    for finger in (True, False):   # 舊版的備份：沒有 .csv；更舊的連指紋都沒有
        d = project(**{"a.py": "old\n", "data.csv": "1\n"}); s = session(d); snap = {"a.py": e.snapshot(d)["a.py"]}; e._write_json(s.snap_path(), snap); open(os.path.join(d, "a.py"), "w").write("ai\n")
        s.data["code"]["changed"] = [{"path": "a.py", "status": "修改"}]; s.save()
        s.mark_expected(e._fp_of({"a.py": e.snapshot(d, fresh=True)["a.py"]})) if finger else os.remove(s.expect_path())
        n = len(s.data["messages"]); assert s.rebase_outside() == [] and len(s.data["messages"]) == n, s.data["messages"][n:]
        s.save()
        if not finger:   # 沒有比對紀錄：先列出檔案讓使用者決定，再按一次才還原
            try: e.revert(U, s.data["id"]); assert 0
            except ValueError as x: assert "還沒有還原" in str(x) and "a.py" in str(x) and rd(d, "a.py") == "ai\n"
        e.revert(U, s.data["id"]); assert rd(d, "a.py") == "old\n" and rd(d, "data.csv") == "1\n"


def claude_stays_in_folder():
    seen = []; run = lambda args, *a, **k: seen.append(args) or mock.Mock(stdout='{"type":"result","result":"x","usage":{}}', stderr="", returncode=0)
    with mock.patch.object(p, "_exec", run), mock.patch.object(p, "find_claude", lambda *a: "claude.exe"):
        for tools, web in (("read", True), ("read", False), ("write", False)): p.call_claude("p", "s", "sonnet", cwd=tempfile.gettempdir(), tools=tools, web=web)
    for a in seen:
        ok = a[a.index("--allowedTools") + 1:] if "--allowedTools" in a else []
        assert not {"Read", "Write", "Edit", "Glob", "Grep"} & set(ok) and "Read" in a[a.index("--tools") + 1], a


def tokens_stay_tokens():
    c = e.make_caps("percent", [{"ai": "gpt"}, {"ai": "claude"}], {"gpt": {"tok": 5000}, "claude": {"pct": 3}}, 10, 9); assert "pct" not in c["gpt"] and c["gpt"]["tok"] == 5000 and c["claude"]["pct"] == 3
    s = session(project(**{"a.py": "1"})); s.data["quota"] = {"mode": "percent", "start": {"gpt": 50}, "used": {"gpt": 1}, "now": {"gpt": 49}, "caps": {}}; s.data["code"]["by"] = {"gpt": 6000}
    assert [h[0] for h in s.over_all(c, True, known=True)] == ["gpt"]


def writer_sees_whole_files():
    """不是 Claude 寫的時候：自己寫過的大檔案、任務提到的舊檔案，修正時要看得到全文，不能只給函式清單讓它猜。"""
    big = lambda tag: "\n".join(f"function {tag}{i}() {{ return {i}; }}  // {'x' * 60}" for i in range(200))
    d = project(**{"old.js": big("old"), "other.js": big("other"), ".env": "KEY=secret-old\n"}); s = session(d); os.makedirs(os.path.join(d, "static"))
    seen = []; r = {"text": "好\n" + B("static/app.js", big("app")), "in": 1, "out": 1}
    def ccall(ai, sys, prompt, **k): seen.append(prompt); return r
    with mock.patch.object(s, "ccall", ccall): s.write_step("做"); s.write_step("修正old.js的錯，還有 .env；跟 my-other.js、other.jsx 無關")
    a, b = seen; assert "function old199" not in a and "return 199; }  // x" not in a, len(a)
    assert big("app") in b and big("old") in b and "function other5()" not in b and "secret-old" not in b and "+function app5()" not in b and b.count("function app150()") == 1, len(b)
    s.data["code"]["writer"] = "claude"
    with mock.patch.object(s, "ccall", ccall): s.write_step("修正 old.js")
    assert "完整內容（要改" not in seen[2]


def reviewer_can_leave():
    d = project(**{"a.py": "1\n"}); s = session(d); s.data["participants"].append({"ai": "gemini"}); s.data["code"]["status"] = "error"; s.data["error"] = "沒登入"; s.save()
    with mock.patch.object(e.Session, "spawn", lambda *a: None), mock.patch.object(p, "configured", lambda *a: True):
        try: e.drop_ai(U, s.data["id"], "gpt"); assert 0
        except ValueError as x: assert "負責寫程式" in str(x)
        e.drop_ai(U, s.data["id"], "gemini")


def slow_mistral_does_not_block():
    p._left_cache["mistral"] = (time.time() - 60, 90)
    def slow(cfg): time.sleep(1); return [{"label": "每月", "left": 80}]
    with mock.patch.object(p, "mistral_usage", slow), mock.patch.object(p, "cli_mode", lambda *a: True):
        t = time.time(); assert p.quota_left("mistral", {}) == 90 and time.time() - t < .5; time.sleep(1.5); assert p.quota_left("mistral", {}) == 80 and p.quota_left("mistral", {}, 0) == 80


def small_ones():
    assert office.clean_design({"pages": ["bullets"]}, {"pages": [{"image": "圖", "points": ["a"], "title": "", "text": ""}]})["pages"] == ["image_right"]
    p._jobs["gpt"] = {"lines": [str(i) for i in range(100, 400)], "n": 400, "urls": [], "done": False, "rc": None, "mode": "login"}; r = p.login_poll("gpt", 398); assert r["lines"] == ["398", "399"] and r["total"] == 400; p._jobs.clear()
    with mock.patch.object(p, "_run_login_check", lambda *a: True): p._refreshing.add("gpt"); p._login_cache["gpt"] = (time.time() + 9, True, "X"); assert p._check_login("gpt", "X") and "gpt" not in p._refreshing
    r = devmode.project_root(); assert not r or devmode.holds_app_source(os.path.dirname(r)) and not devmode.holds_app_source(r) and not devmode.holds_app_source(tempfile.gettempdir())
    miss = []; bad_js = syntaxcheck._check_js([{"path": "a.js", "line0": 1, "code": "var a = '<!-- <script>';"}, {"path": "b.js", "line0": 1, "code": "var = 1;"}], miss); assert [x["path"] for x in bad_js] == ["b.js"] and not miss, (bad_js, miss)


for name, fn in [(k, v) for k, v in list(globals().items()) if callable(v) and getattr(v, "__module__", "") == "__main__" and k not in ("check", "project", "session", "B", "rd")]: check(name, fn)
print("ALL OK" if not bad else f"FAIL {bad}"); sys.exit(bool(bad))
