"""「不知道」不能當成「沒有」：查太久、讀不到、沒讀完的時候，不能說錯話，也不能做出收不回來的事。不呼叫真的 AI。"""
import json, os, shutil, subprocess, sys, tempfile, threading, time, types
from unittest import mock
T = tempfile.mkdtemp(); os.environ["APPDATA"] = T; sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import storage, providers as p, engine as e, main, office, rsi, websearch, gate
assert storage.APP_DIR.startswith(T)
U = {"sub": "unsure", "email": "", "name": "T", "picture": ""}; cfg = storage.load_config()

# 1 查登入狀態逾時：沿用上次的結果；從來沒查到過就是 None（檢查中），不能變成「沒登入」
p.find_cli = lambda a, c: "X"
def boom(*a, **k): raise subprocess.TimeoutExpired("x", 25)
yes = lambda *a, **k: types.SimpleNamespace(returncode=0, stdout='{"loggedIn": true}', stderr="")
no = lambda *a, **k: types.SimpleNamespace(returncode=1, stdout='{"loggedIn": false}', stderr="Not logged in")
for a in ("claude", "gpt", "gemini"):
    p._run = yes; assert p.logged_in(a, cfg, fresh=True) is True
    p._run = boom; assert p.logged_in(a, cfg, fresh=True) is True, a
    p._run = no; assert p.logged_in(a, cfg, fresh=True) is False
    p._login_cache.clear(); p._run = boom; assert p.logged_in(a, cfg, fresh=True) is None and p.configured(a, cfg) is None and main.public_config(cfg)["cli"][a]["logged"] is None
try: p.test("claude", cfg); raise SystemExit("FAIL")
except p.ProviderError as x: assert "太忙" in str(x) and "還沒登入" not in str(x)
print("PASS 1 login unknown is not logged out")

# 2 錯誤訊息剛好提到 login：查過真的沒登入才說沒登入
def err(text, run):
    p._login_cache["claude"] = (time.time() - 99, True, "X"); p._run = run
    try: p._cli_error("claude", text)
    except p.ProviderError as x: return str(x)
assert "尚未登入" not in err("cannot parse https://a.tw/login-page", yes) and "尚未登入" in err("please login", no) and "尚未登入" in err("API Error: 401", yes)
assert "沒有說原因" in err("", yes) and "可以按重試" in err("  \n", yes) and "沒有說原因" not in err("boom", yes); print("PASS 2 the word login")

# 3 按「登入」：畫面以為沒登入、其實有 → 不能沒問過就登出；確認過的重新登入才先登出
out = []; h = types.SimpleNamespace(_authed=lambda: True, _beat=lambda: None, _send=lambda code, body, *a: out.append((code, body))); did = []
def post(**body):
    out.clear(); did.clear(); h.path = "/api/ai-console"; h._json = lambda: body; main.Handler.do_POST(h); return out[-1], list(did)
main.STATE["user"] = U; p.login_start = lambda a, m, c: did.append("login"); p.env_login = lambda a: ""
def bye(a, c):
    did.append("logout")
    if fail: raise p.ProviderError("不行")
p.logout, fail = bye, False
p.logged_in = lambda *a, **k: True; assert post(ai="gpt", mode="login") == ((200, {"ok": True, "already": True}), []) and post(ai="gpt", mode="login", relogin=True)[1] == ["logout", "login"]
fail = True; assert post(ai="gpt", mode="login", relogin=True) [1] == ["logout"] and "不行" in str(out[-1])
p.logged_in = lambda *a, **k: False; assert post(ai="gpt", mode="login", relogin=True)[1] == ["logout", "login"] and post(ai="gpt", mode="login")[1] == ["login"]
print("PASS 3 login never signs out unasked")

# 4 程式碼備份不見了、壞了：不能只備份一部分，不然「還原」會把其他檔案當成 AI 新增的刪掉
F = tempfile.mkdtemp(); put = lambda n, t: open(os.path.join(F, n), "w", encoding="utf-8", newline="").write(t); read = lambda n: open(os.path.join(F, n), encoding="utf-8").read()
put("a.py", "a = 1\n"); put("b.py", "b = 1\n"); put("c.py", "c = 1\n")
def session(sid="ab12cd34ef56"):
    s = e.Session(U, "題目", F, [{"ai": "gpt"}, {"ai": "gemini"}], {}, cfg); s.data.update(id=sid, stage="code_done", status="consensus", code={"writer": "gpt", "folder": F, "status": "approved", "changed": [], "review_rounds": 1, "budget": 9, "used": 0, "by": {}, "snap2": True})
    e._write_json(s.snap_path(), e.snapshot(F), errors="surrogateescape", ensure_ascii=False); s.mark_expected(); s.save(); return s
for broken in (lambda x: os.remove(x), lambda x: open(x, "w").write("{壞")):
    s = session(); put("b.py", "使用者改的\n"); broken(s.snap_path())
    try: e.revert(U, s.data["id"]); raise SystemExit("備份壞了不能說還原好了")
    except ValueError as x: assert "沒辦法還原" in str(x)
    assert sorted(os.listdir(F)) == ["a.py", "b.py", "c.py"] and read("b.py") == "使用者改的\n" and sorted(s.load_snap()) == ["a.py", "b.py", "c.py"]; put("b.py", "b = 1\n")
s = session(); put("b.py", "又改\n"); real = s.load_snap
def locked(): raise PermissionError("鎖住")
s.load_snap = locked
try: s.rebase_outside(); raise SystemExit("FAIL")
except ValueError as x: assert "稍後再試" in str(x) and "b = 1\n" == real()["b.py"]
print("PASS 4 lost backup never deletes files")

# 5 檔案暫時被鎖住：不是被刪掉，原版備份要留著，也不能說有人在外面改過
put("b.py", "b = 1\n"); s = session(); snap = e.snapshot
e.snapshot = lambda f, fresh=False: {r: t for r, t in snap(f, fresh).items() if r != "b.py"}
assert s.outside_changes() == [] and s.rebase_outside() == [] and s.load_snap()["b.py"] == "b = 1\n"
os.rename(os.path.join(F, "b.py"), os.path.join(F, "B.py")); e.snapshot = snap; assert s.outside_changes() == ["B.py", "b.py"]; os.rename(os.path.join(F, "B.py"), os.path.join(F, "b.py"))   # 只改大小寫：還是要看得出來
os.remove(os.path.join(F, "b.py")); assert s.outside_changes() == ["b.py"] and s.rebase_outside() == ["b.py"] and "b.py" not in s.load_snap(); print("PASS 5 locked file is not deleted")

# 6 專案資料夾不見了：回答、繼續、重試都要說，不能默默當成沒有專案
g = e.Session(U, "題目", F, [{"ai": "gpt"}, {"ai": "gemini"}, {"ai": "claude"}], {}, cfg); g.data["folder"] = F + "_沒有"; ran = []; e.Session.spawn = lambda self, *a: ran.append(a)
for stage, status, do in (("awaiting_user", "waiting", lambda i: e.answer(U, i, ["x"])), ("done", "limit", lambda i: e.extend(U, i, {})), ("debate", "error", lambda i: e.retry(U, i))):
    g.data.update(id="b" * 12, stage=stage, status=status, questions=[{"q": "a", "options": []}]); g.save()
    with mock.patch.object(p, "configured", lambda *a: True):
        try: do(g.data["id"]); raise SystemExit("FAIL " + stage)
        except ValueError as x: assert "找不到專案資料夾" in str(x), x
assert not ran; e._need_project(g, F); print("PASS 6 missing project folder")

# 7 登入狀態查不到時照樣能開始（真的沒登入，官方工具會說）；確定沒登入才擋
parts = [{"ai": "gpt"}, {"ai": "gemini"}]
with mock.patch.object(p, "configured", lambda *a: None): assert e.start(U, "題目", "", parts, {})
with mock.patch.object(p, "configured", lambda *a: False):
    try: e.start(U, "題目", "", parts, {}); raise SystemExit("FAIL")
    except ValueError as x: assert "還沒連上" in str(x)
print("PASS 7 unknown login does not block")

# 8 太大的檔案：不能說「沒有找到」「找不到這個檔案」
put("big.py", "x = 1  # 目標字\n" * 200000); e._listed.clear()
r = e.read_project(F, "?目標字"); assert r[0] == "" and "big.py" in r[1] and "沒有搜尋" in r[1], r
assert "太大" in e.read_project(F, "big.py:1-5")[1] and "找不到這個檔案" in e.read_project(F, "nope.py")[1] and e.read_project(F, "?絕對沒有這個")[0] == "" and "a.py:1" in e.read_project(F, "?a = 1")[1]
os.remove(os.path.join(F, "big.py")); e._listed.clear(); assert e.read_project(F, "?絕對沒有這個") == ("?絕對沒有這個", "（沒有找到）"); print("PASS 8 unread is not missing")

# 9 專案的規則檔讀不到：跟常駐規則檔一樣要提醒
open(os.path.join(F, "CLAUDE.md"), "wb").write(b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 8)
r = e.load_rules(F, []); assert r and r["missing"] == "CLAUDE.md", r
put("CLAUDE.md", "要用繁體中文"); assert e.load_rules(F, [])["missing"] == "" and "繁體" in e.load_rules(F, [])["content"]; print("PASS 9 unreadable project rules")

# 10 網頁沒讀完：找不到原文不能說 AI 造假；讀完了才能說
QUOTE = "這一句話在網頁的最後面才會出現喔"; page = ("<p>" + "前面的內容。" * 200 + "</p>").encode() + f"<p>{QUOTE}</p>".encode()
def opened(cap):
    class R:
        headers = types.SimpleNamespace(get_content_type=lambda: "text/html", get_content_charset=lambda: "utf-8")
        def __init__(s): s.d = page
        def __enter__(s): return s
        def __exit__(s, *a): pass
        def read1(s, n): x, s.d = s.d[:1000], s.d[1000:]; return x
    with mock.patch.object(websearch, "MAX_PAGE", cap), mock.patch.object(websearch.urllib.request.OpenerDirector, "open", lambda *a, **k: R()): return websearch._open_page("http://a.tw/x")
why = lambda got, q: gate._why("http://a.tw/x", q, "", None, None, {"http://a.tw/x": got})
assert why(opened(10 ** 6), QUOTE) == "" and "找不到這段原文" in why(opened(10 ** 6), "網頁裡根本沒有出現過的一句話")
assert why(opened(1500), QUOTE) == gate.SOFT[1] and why(opened(1500), "前面的內容。前面的內容。前面的內容。") == ""; print("PASS 10 half-read page")

# 11 簡報一頁放不下的列數：要請 AI 拆頁，不能默默不見；改好就不再提
deck = office.clean_deck(office.clean_deck({"title": "t", "pages": [{"title": "表", "points": ["名稱｜數量"] + [f"項目{i}｜{i}" for i in range(12)]}]}))
s.data["code"]["doc"] = {"deck": deck, "kinds": ["pptx"]}; assert any("3 點沒有放進去" in x for x in s.doc_dull()), s.doc_dull()
s.data["code"]["doc"] = {"deck": office.clean_deck({"title": "t", "pages": [{"title": "表", "points": ["名稱｜數量", "甲｜1", "乙｜2"]}]}), "kinds": ["pptx"]}; assert not s.doc_dull(); print("PASS 11 nothing silently cut")

# 12 RSI：進度檔讀不到不能當成全新的；通過的版本少了檔案不能安裝
rsi.S.clear(); os.makedirs(rsi.DIR, exist_ok=True)
with mock.patch.object(storage, "_load_json", lambda x: locked()):
    try: rsi._load(); raise SystemExit("FAIL")
    except ValueError as x: assert "稍後再試" in str(x) and not rsi.S
os.makedirs(rsi.GOOD, exist_ok=True); open(os.path.join(rsi.GOOD, "a.py"), "w").write("1"); rsi._load(); assert rsi._good_ok()
rsi.S["good"] = rsi._stamp(rsi._hashes(rsi.GOOD)); assert rsi._good_ok(); os.remove(os.path.join(rsi.GOOD, "a.py")); assert not rsi._good_ok()
rsi.S.update(files=["a.py"], steps=[], base=rsi._hashes(F))
with mock.patch.object(rsi.devmode, "is_on", lambda: True), mock.patch.object(rsi.devmode, "source_dir", lambda: F):
    try: rsi.apply(); raise SystemExit("FAIL")
    except ValueError as x: assert "不完整" in str(x) and read("a.py") == "a = 1\n"
print("PASS 12 RSI")

# 13 紀錄暫時讀不到：留在清單上；恢復預設要真的刪掉；刪不掉要說
rows = storage.list_debates("unsure"); stat = os.stat; assert rows
with mock.patch.object(storage.os, "stat", lambda x, *a, **k: locked() if str(x).endswith(".json") else stat(x, *a, **k)):
    assert {r["id"] for r in storage.list_debates("unsure")} == {r["id"] for r in rows}
    keep = dict(storage._summary); storage._summary.clear(); assert "暫時讀不到" in storage.list_debates("unsure")[0]["topic"]; storage._summary.update(keep)
storage.save_prefs({"rounds": 3})
with mock.patch.object(storage.os, "remove", lambda x: locked()):
    try: storage.reset_prefs(); raise SystemExit("FAIL")
    except PermissionError: pass
storage.reset_prefs(); storage.reset_prefs(); assert storage.load_prefs() == storage.clean_prefs({}) or not storage.load_prefs(); print("PASS 13 records and prefs")

# 14 討論已經到總輪數上限：按「讓它退出」失敗時，AI 不能真的被退出
g.data.update(id="c" * 12, folder="", stage="done", status="limit", left={}, messages=[{"agent": a, "kind": "debate", "round": e.MAX_TOTAL_ROUNDS, "body": "x"} for a in ("gpt", "gemini", "claude")]); g.save()
try: e.drop_ai(U, "c" * 12, "gpt"); raise SystemExit("FAIL")
except ValueError as x: assert "總輪數上限" in str(x) and not storage.load_debate("unsure", "c" * 12)["left"]
print("PASS 14 failed drop changes nothing"); shutil.rmtree(F, ignore_errors=True)
