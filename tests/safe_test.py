"""檔案安全、審查真的做完、資料真的送到：用模擬 AI 重現 2026-12-22 找到的 15 個問題。"""
import os, sys, time, json, types, tempfile
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"])
sys.path.insert(0, r"C:\claude\AI討論\app")
import engine as e, providers as p, storage, syntaxcheck
assert storage.APP_DIR.startswith(T)
p.configured = lambda *a: True; p.quota_left = lambda *a, **k: None; real_claude = p.call_claude
U = {"sub": "safe", "email": "", "name": "T", "picture": ""}; H = {}; n = [0]
def rd(*f): f = os.path.join(*f); return open(f, encoding="utf-8", newline="").read() if os.path.exists(f) else None
def wr(f, t, enc="utf-8"): os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w", encoding=enc, newline="").write(t); return f
def R(t): return {"text": t, "in": 10, "out": 1, "cost": 0}
def fake(ai, system, prompt, cfg, **k):
    if "會議書記" in system: return R("結論\n需要寫程式：是")
    if "程式碼審查" in system: H["rev"].append((ai, prompt)); return R(H["review"](ai))
    if "實際修改專案程式碼" in system: H["w"].append(prompt); return R(H["write"](k.get("cwd"), k.get("edited")))
    return R('x\n```json\n{"stance":"agree","proposal":"p"}\n```')
p.call = fake; OK = lambda ai: '好\n```json\n{"approve": true, "issues": []}\n```'
def wait(i):
    while i in e._running or i in e._settling: time.sleep(.02)
    return storage.load_debate("safe", i)
def code(files, write, review=OK, ais=("claude", "gpt"), rounds=1):
    n[0] += 1; F = os.path.join(T, f"p{n[0]}"); H.update(write=write, review=review, rev=[], w=[])
    for k, v in files.items(): wr(os.path.join(F, k), v)
    i = H["sid"] = e.start(U, "題目", F, [{"ai": a} for a in ais], {"clarify": False, "max_rounds": 2, "quota_mode": "tokens"}); wait(i)
    e.start_coding(U, i, F, ais[0], rounds, 250000); return i, F, wait(i)
def back(i): e.revert(U, i); return storage.load_debate("safe", i)["messages"][-1]["body"]
def put(name, text): return lambda cwd, ed: (wr(os.path.join(cwd, name), text), "好")[1]
def fails(f, word):
    try: f()
    except ValueError as x: assert word in str(x), x
    else: raise AssertionError("應該要擋下")
body = lambda d: "\n".join(m.get("body") or "" for m in d["messages"])

# 1. 大檔改小後還原：回到原本的內容；大到沒有備份的，不能刪、要說清楚
big = "x = 1  # 說明\n" * 27000; i, F, d = code({"big.py": big}, put("big.py", big[:len(big) * 9 // 10])); back(i); assert rd(F, "big.py") == big
huge = "x = 1\n" * 340000; t0 = time.time(); i, F, d = code({"h.py": huge}, put("h.py", "small = 1\n")); assert [c["status"] for c in d["code"]["changed"]] == ["修改"] and d["code"]["unseen"] == ["h.py"] and "沒看完" in d["phase"] and "請自己確認：h.py" in body(d) and "沒有備份內容：h.py" in back(i) and rd(F, "h.py") == "small = 1\n"; print("PASS big files")
# 2. 寫到一半停止、出錯：半成品要能還原
for exc in (p.Cancelled, p.ProviderError, p.SlowError):
    for known in (True, False):
        def half(cwd, ed):
            f = wr(os.path.join(cwd, "a.py"), "HALF"); wr(os.path.join(cwd, "new.py"), "HALF")
            if known: ed["files"] = {f, os.path.join(cwd, "new.py")}
            raise exc("中斷")
        i, F, d = code({"a.py": "ORIG"}, half); assert len(d["code"]["changed"]) == 2, d["code"]["changed"]; b = back(i); assert rd(F, "a.py") == "ORIG" and rd(F, "new.py") is None and "回到寫程式之前" in b, b
print("PASS half-written files restored")
# 3. 選錯資料夾：擋下，備份不動；選對了照常
i, F, d = code({"a.py": "ORIG", "b.py": "B"}, put("a.py", "AI")); N = F + "_new"; os.rename(F, N); O = os.path.join(T, "other"); wr(os.path.join(O, "z.txt"), "別的專案"); wr(os.path.join(O, "a.py"), "別的")
fails(lambda: e.reload_files(U, i, O), "可能選錯"); e.reload_files(U, i, N); back(i); assert rd(N, "a.py") == "ORIG" and rd(O, "a.py") == "別的"; print("PASS wrong folder refused")
# 4. Claude 寫的時候使用者改了別的檔案：暫停，還原不會蓋掉
def both(cwd, ed): ed["files"] = {wr(os.path.join(cwd, "a.py"), "AI")}; wr(os.path.join(cwd, "mine.txt"), "我剛改的"); wr(os.path.join(cwd, "mine2.txt"), "我新增的"); return "好"
i, F, d = code({"a.py": "ORIG", "mine.txt": "舊"}, both); assert d["code"]["status"] == "paused" and d["code"]["pause"]["files"] == ["mine.txt", "mine2.txt"], d["code"]
b = back(i); assert (rd(F, "a.py"), rd(F, "mine.txt"), rd(F, "mine2.txt")) == ("ORIG", "我剛改的", "我新增的") and "回到寫程式之前" in b, b; print("PASS user's edits kept")
# 5. AI 改過、使用者又改：不能說已經完全還原
i, F, d = code({"a.py": "L1\nL2\n", "b.py": "B"}, lambda cwd, ed: (wr(os.path.join(cwd, "a.py"), "AI\nL2\n"), wr(os.path.join(cwd, "b.py"), "AI"), "好")[2]); wr(os.path.join(F, "a.py"), "AI\nUSER\n"); b = back(i)
assert rd(F, "a.py") == "AI\nUSER\n" and rd(F, "b.py") == "B" and "沒有完全還原" in b and "a.py" in b and "b.py" not in b, b; print("PASS honest revert message")
# 6. 有人還沒審就中斷：不算通過
i, F, d = code({"a.py": "1"}, put("a.py", "x = 2\n"), lambda ai: (e.stop(H["sid"]), OK(ai))[1], ("claude", "gpt", "grok")); assert d["code"]["status"] == "stopped" and len(H["rev"]) == 1, d["code"]["status"]
hit, able = e.Session.budget_hit, e.Session.able; e.Session.able = lambda s: []; e.Session.budget_hit = lambda s, code=False: bool(code and len(H.get("rev") or []) >= 1)
i, F, d = code({"a.py": "1"}, put("a.py", "x = 2\n"), OK, ("claude", "gpt", "grok")); e.Session.budget_hit, e.Session.able = hit, able; assert d["code"]["status"] == "limit" and len(H["rev"]) == 1, d["code"]["status"]
i, F, d = code({"a.py": "1"}, put("a.py", "x = 2\n"), OK, ("claude", "gpt", "grok")); assert d["code"]["status"] == "approved" and len(H["rev"]) == 2; print("PASS everyone reviews")
# 7. 語法沒檢查到：審查的 AI 和使用者都要知道
br = syntaxcheck._browser; syntaxcheck._browser = lambda: ""; i, F, d = code({"a.js": "1"}, put("a.js", "let a = ;(")); syntaxcheck._browser = br
assert "沒有發現語法錯誤" not in H["rev"][0][1] and "沒有完成" in H["rev"][0][1] and "語法檢查沒有完成" in body(d) and "a.js" in body(d)
m = []; wr(os.path.join(T, "s", "b.py"), "a = '中文'", "cp950"); assert syntaxcheck.check(os.path.join(T, "s"), ["b.py"], m) == [] and "b.py" in m[0]; print("PASS unchecked syntax told")
# 8. 變更很長：6 萬字以內一次看完；更長就分批，全部看完（細節在 bigproj_test）
long = lambda k: "".join(f"v{x} = {x}  # 註解註解註解\n" for x in range(k)) + "LAST = 1\n"
i, F, d = code({"a.py": ""}, put("a.py", long(2000))); assert "LAST" in H["rev"][0][1] and d["code"]["unseen"] == [] and len(H["rev"]) == 1
i, F, d = code({"a.py": "", "z.py": ""}, lambda cwd, ed: (wr(os.path.join(cwd, "a.py"), "x = 1\n"), wr(os.path.join(cwd, "z.py"), long(8000)), "好")[2]); assert d["code"]["unseen"] == [] and d["code"]["status"] == "approved" and len(H["rev"]) > 1 and "LAST" in H["rev"][-1][1]; print("PASS long diffs")
# 9. 沒寫完的檔案：不寫入、不吃掉下一個檔案、請它補寫、不能通過
two = ["<<<FILE a.py>>>\nx = 1\n<<<FILE b.py>>>\ny = 2\n<<<END>>>", "<<<FILE a.py>>>\nx = 1\n<<<END>>>"]
i, F, d = code({"q.py": "1"}, lambda cwd, ed: two[len(H["w"]) - 1], ais=("gpt", "claude"), rounds=2); assert (rd(F, "a.py"), rd(F, "b.py"), d["code"]["status"]) == ("x = 1\n", "y = 2\n", "approved") and "a.py 沒有寫完" in body(d) and "a.py 上次沒有寫完" in H["w"][1], (rd(F, "a.py"), rd(F, "b.py"), d["code"]["status"])
i, F, d = code({"q.py": "1"}, lambda cwd, ed: two[0], ais=("gpt", "claude")); assert d["code"]["status"] == "limit" and rd(F, "a.py") is None and not H["rev"]; print("PASS unfinished files")
# 10. 文字 "false" 不是核准
for v, st in (('"false"', "limit"), ('"true"', "approved"), ("null", "limit")):
    i, F, d = code({"a.py": "1"}, put("a.py", "x = 2\n"), lambda ai: '說明\n```json\n{"approve": %s, "issues": "整句意見"}\n```' % v); assert d["code"]["status"] == st, (v, d["code"]["status"])
    assert [m["issues"] for m in d["messages"] if m["kind"] == "review"] == [["整句意見"]]
print("PASS approve")
# 11. 舊的中文檔（Big5）、UTF-16、被切斷的最後一個字
Z = "台北市人口統計，第一季"
for enc in ("cp950", "utf-8", "utf-8-sig", "utf-16"): assert e.decode(Z.encode(enc)) == Z, enc
assert e.decode("a中".encode("cp950")) == "a中" and e.decode(Z.encode()[:-1], True) == Z[:-1] and e.decode(Z.encode("cp950")[:-1], True) == Z[:-1] and e.decode(b"\x89PNG\0\0") is None
P = os.path.join(T, "b5"); f = wr(os.path.join(P, "資料.txt"), Z, "cp950"); a = e.load_attachments([{"path": f}]); assert a[0]["content"] == Z and e.read_rules_file(f) == Z and Z in e.read_project(P, "資料.txt")[1] and Z in e.project_digest(P) and e.scan_attachments(a, P)[0] == []
i, F, d = code({"q.py": "1"}, put("n.py", "x = 1\n")); wr(os.path.join(F, "c.py"), "# " + Z, "cp950"); e.reload_files(U, i); H["write"] = put("c.py", "# 改成別的"); e.feedback(U, i, "改"); d = wait(i); assert d["code"]["status"] == "approved" and Z in H["rev"][-1][1]; back(i); assert open(os.path.join(F, "c.py"), "rb").read() == ("# " + Z).encode("cp950"); print("PASS old Chinese files")
# 12. 附加檔不見了：開始前就說，不花額度
fails(lambda: e.start(U, "題", "", [{"ai": "claude"}, {"ai": "gpt"}], {"files": e.load_attachments([{"path": os.path.join(T, "沒了.txt"), "name": "沒了.txt"}])}), "沒了.txt"); print("PASS missing attachment")
# 13. 規則檔太長：說清楚哪份沒送出
L, M = wr(os.path.join(T, "r", "長.md"), "字" * 12500), wr(os.path.join(T, "r", "後面.md"), "重要規則"); r = e.load_rules("", [L, M]); assert r["name"] == "長.md" and r["cut"] == ["長.md"] and r["unsent"] == ["後面.md"] and len(r["content"]) <= e.RULES_CAP
s = e.Session(U, "x", "", [{"ai": "claude"}, {"ai": "gpt"}], {"rules": r}, storage.load_config()); e._rules_note(s); assert "後面.md 完全沒有送給 AI" in body(s.data) and "長.md 只用了" in body(s.data); s.data["rules"] = {**r, "cut": [], "unsent": []}; e._rules_note(s); assert "⚠️" not in s.data["messages"][-1]["body"]; print("PASS rules told")
# 14. 空的搜尋、沒列完的搜尋，不算看過
V = os.path.join(T, "u"); wr(os.path.join(V, "a.py"), "ab = 1\n" * 50 + "zz = 2\n"); s = e.Session(U, "x", V, [{"ai": "claude"}, {"ai": "gpt"}], {}, storage.load_config())
assert e.read_project(V, "?")[0] == e.read_project(V, "?a")[0] == e.read_project(V, "?ab")[0] == "" and "共 50 處" in e.read_project(V, "?ab")[1] and e.read_project(V, "?zz")[0] == "?zz" and s.unseen("a.py:3 有錯", ["?"]) and s.unseen("a.py:51 有錯", ["?zz"]) == []; print("PASS empty search is not reading")
# 15. 同名的附加檔分得開，核對時各看各的
fs = e.load_attachments([{"path": wr(os.path.join(T, k, "同名.txt"), f"這是{k}的內容")} for k in "xyz"]); assert [f["name"] for f in fs] == ["同名.txt", "同名-2.txt", "同名-3.txt"]
s = e.Session(U, "x", "", [{"ai": "claude"}, {"ai": "gpt"}], {"files": fs}, storage.load_config()); c = lambda src, q: s.gate("claude", '好\n```json\n{"proposal":"p","claims":[{"text":"t","source":"%s","quote":"%s"}]}\n```' % (src, q), [])[0][0]["ok"]
assert c("同名.txt", "這是x的內容") and c("同名-2.txt", "這是y的內容") and not c("同名.txt", "這是y的內容"); print("PASS same names")
# Claude 逐步輸出：正常、停止、逾時都知道動過哪些檔案
ev = lambda **k: json.dumps(k); log = "\n".join([ev(type="system"), ev(type="assistant", message={"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": r"C:\x\r.py"}}, {"type": "tool_use", "name": "Edit", "input": {"file_path": r"C:\x\a.py"}}]})])
p.find_claude = lambda *a: r"C:\x\claude.exe"; got = {}; args = []
p._exec = lambda a, *x, **k: args.append(a) or types.SimpleNamespace(stdout=log + "\n" + ev(type="result", result="完成", usage={"output_tokens": 3}) + "\n" + ev(type="system", subtype="task_summary", detail="x"), stderr="", returncode=0)   # 2026-12 起結果後面還有一行摘要
r = real_claude("q", "s", "sonnet", T, "write", edited=got); assert r["text"] == "完成" and r["out"] == 3 and got["files"] == {r"C:\x\a.py"} and "stream-json" in args[0] and "--verbose" in args[0]
real_claude("q", "s", "sonnet"); assert "stream-json" not in args[1] and args[1][args[1].index("--output-format") + 1] == "json"
for make in (lambda: p.subprocess.TimeoutExpired("x", 1, log + '\n{"type":"assi'), lambda: p.Cancelled("停")):
    x = make(); x.output = log + '\n{"type":"assi'; got = {}
    def boom(*a, **k): raise x
    p._exec = boom
    try: real_claude("q", "s", "sonnet", T, "write", edited=got)
    except (p.SlowError, p.Cancelled): assert got["files"] == {r"C:\x\a.py"}
    else: raise AssertionError
assert p._edited("看不懂的輸出") is None; print("PASS claude edit log")
print("ALL OK")
