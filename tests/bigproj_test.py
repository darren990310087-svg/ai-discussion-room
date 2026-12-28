"""做大東西（例如整個網站）：結論附清單、照清單分批寫完、審查分批看完才算通過、新專案不要求最小修改。AI 是假的。"""
import json, os, re, sys, tempfile, time
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"])
sys.path.insert(0, r"C:\claude\AI討論\app")
import engine as e, providers as p, storage
assert storage.APP_DIR.startswith(T)
p.configured = lambda *a: True; p.quota_left = lambda *a, **k: None
U = {"sub": "big", "email": "", "name": "T", "picture": ""}; H = {}; n = [0]
def R(t): return {"text": t, "in": 10, "out": 1, "cost": 0}
def J(o): return f"\n```json\n{json.dumps(o, ensure_ascii=False)}\n```"
def fake(ai, system, prompt, cfg, **k):
    if "會議書記" in system: H["sum"] = prompt; return R("【答案】\n做網站\n" + H["items"] + "\n需要寫程式：是")
    if "程式碼審查" in system: H["rev"].append((ai, prompt)); return R(H["review"](ai, prompt))
    if "實際修改專案程式碼" in system: H["w"].append((system, prompt)); return R(H["write"](k.get("cwd"), prompt))
    return R('x\n```json\n{"stance":"agree","proposal":"p"}\n```')
p.call = fake; OK = lambda ai, q: "好" + J({"approve": True, "issues": []})
def wait(i):
    while i in e._running or i in e._settling: time.sleep(.02)
    return storage.load_debate("big", i)
def wr(f, t):
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, "w", encoding="utf-8", newline="") as o: o.write(t)
def code(write, items=(), files=(), review=OK, ais=("claude", "gpt", "gemini"), rounds=2):
    n[0] += 1; F = os.path.join(T, f"p{n[0]}"); os.makedirs(F); H.update(write=write, review=review, rev=[], w=[], items=("【要做的項目】\n" + "\n".join(f"- {x}" for x in items)) if items else "")
    for k, v in dict(files).items(): wr(os.path.join(F, k), v)
    i = H["sid"] = e.start(U, "做一個網站", F, [{"ai": a} for a in ais], {"clarify": False, "max_rounds": 2, "quota_mode": "tokens"}); wait(i)
    e.start_coding(U, i, F, ais[0], rounds, 250000); return i, F, wait(i)
body = lambda d: "\n".join(m.get("body") or "" for m in d["messages"])
asked = lambda q: [int(x) for x in re.findall(r"\d+", re.search(r"這次先做第 ([\d、]+) 項", q)[1])]

# 1. 結論裡的清單：各種寫法都讀得到，後面的「仍有分歧」不能被吃掉
for t in ("甲\n【要做的項目】\n- 首頁\n- 登入頁\n\n仍有分歧：乙", "甲\n## 【要做的項目】：\n1. 首頁\n2、登入頁\n**仍有分歧：**乙", "甲\n**【要做的項目】**\n\n* 首頁\n* 登入頁\n仍有分歧：乙"):
    a, b = e.split_items(t); assert b == ["首頁", "登入頁"] and a.startswith("甲") and "仍有分歧：" in a and "首頁" not in a, (a, b)
assert e.split_items("沒有清單\n- 一般的條列") == ("沒有清單\n- 一般的條列", []) and len(e.split_items("【要做的項目】\n" + "- 頁\n" * 299)[1]) == e.MAX_ITEMS; print("PASS list in the conclusion")

# 2. 12 項的網站：分批寫到全部做完才審，新專案不要求最小修改
items = [f"第{k}頁：完整內容" for k in range(1, 13)]
def site(cwd, q):
    now = asked(q)
    for k in now: wr(os.path.join(cwd, f"p{k}.html"), f"<h1>{k}</h1>\n")
    return "做了幾頁" + J({"add": [], "done": now})
i, F, d = code(site, items); c = d["code"]
assert [asked(q) for _, q in H["w"]] == [[1, 2, 3, 4, 5], [6, 7, 8, 9, 10], [11, 12]] and len(os.listdir(F)) == 12 and all(x["done"] for x in c["plan"]) and c["status"] == "approved", (c, len(H["w"]))
assert d["final"]["items"] == items and "**要做的項目**\n- 第1頁" in d["final"]["text"] and "全部的頁面" in H["sum"] and "【要做的項目】" not in d["final"]["text"]
assert "不要列成一項" in H["sum"]; assert "從零開始的新專案" in H["w"][0][0] and "最小" not in H["w"][0][0].split("【內建規則結束】")[0][:300] and "最小必要變更" not in H["w"][0][0] and "json" not in body(d) and "[做好了] 第12頁" in H["rev"][0][1] and "漏做" in H["rev"][0][1]
e.feedback(U, i, "標題改紅色"); wait(i); assert "最小必要變更" in H["w"][-1][0] and "這次先做第" not in H["w"][-1][1]   # 做完之後的修正：只改要改的
e.revert(U, i); assert not any(x["done"] for x in storage.load_debate("big", i)["code"]["plan"]) and os.listdir(F) == []; print("PASS written in batches until done")

# 3. 小修改：跟以前一樣，寫一次、每個人審一次；寫的人自己發現很多時可以加清單
i, F, d = code(lambda cwd, q: (wr(os.path.join(cwd, "a.py"), "x = 2\n"), "好")[1], files={"a.py": "x = 1\n"}); assert len(H["w"]) == 1 and len(H["rev"]) == 2 and "最小必要變更" in H["w"][0][0] and "分批審查" not in H["rev"][0][1] and "# 要做的項目" not in H["w"][0][1] + H["rev"][0][1]
def add(cwd, q): wr(os.path.join(cwd, f"{len(H['w'])}.py"), "x = 1\n"); return "好" + J({"add": ["甲", "乙", "甲", 5, ""], "done": [1]} if len(H["w"]) == 1 else {"done": ["2", 99, None]})
i, F, d = code(add); assert [(x["text"], x["done"]) for x in d["code"]["plan"]] == [("甲", True), ("乙", True)] and len(H["w"]) == 2 and asked(H["w"][1][1]) == [2]; print("PASS small changes stay the same")

# 4. 一直不回報：試兩次就停，審查的人和使用者都要知道，不能無限跑
i, F, d = code(lambda cwd, q: (wr(os.path.join(cwd, "a.py"), "x = 2\n"), "好")[1], items[:3]); assert len(H["w"]) == 3 and "[寫的人沒有回報做完] 第1頁" in H["rev"][0][1] and "沒有回報這幾項做完" in body(d) and d["code"]["status"] == "approved", len(H["w"]); print("PASS never loops")

# 4c. Claude 直接寫的腳本，中文也不能亂碼；還原時有檔案被開著：其他的照樣還原，關掉後再按一次就好
import ctypes; K = ctypes.windll.kernel32; K.CreateFileW.restype = ctypes.c_void_p
def fake2(ai, system, prompt, cfg, **k):
    if "edited" in k: k["edited"]["files"] = [os.path.join(k["cwd"], x) for x in ("a.bat", "b.ps1", "c.csv", "d.csv", "e.txt")]
    return fake(ai, system, prompt, cfg, **k)
p.call = fake2
def scripts(cwd, q):
    for x, t in (("a.bat", "chcp 65001 >nul\necho 中文\n"), ("b.ps1", "echo 中文\n"), ("c.csv", "AI"), ("d.csv", "AI"), ("e.txt", "新的")): wr(os.path.join(cwd, x), t)
    return "好"
i, F, d = code(scripts, files={"c.csv": "old", "d.csv": "old", "b.ps1": "echo 1\n"}); rd = lambda x: open(os.path.join(F, x), "rb").read()
assert rd("a.bat") == "chcp 65001 >nul\r\necho 中文\r\n".encode() and rd("b.ps1") == b"\xef\xbb\xbf" + "echo 中文\n".encode() and rd("e.txt") == "新的".encode() and d["code"]["status"] == "approved", (rd("a.bat"), rd("b.ps1"))
h = K.CreateFileW(os.path.join(F, "c.csv"), 0x80000000, 1, None, 3, 0, None)
try: e.revert(U, i); raise SystemExit("應該要說 c.csv 沒有還原")
except ValueError as x: assert "c.csv 沒有還原" in str(x) and "d.csv" not in str(x), x
finally: K.CloseHandle(ctypes.c_void_p(h))
assert rd("c.csv") == b"AI" and rd("d.csv") == b"old" and rd("b.ps1") == b"echo 1\n" and sorted(os.listdir(F)) == ["b.ps1", "c.csv", "d.csv"] and [x["path"] for x in storage.load_debate("big", i)["code"]["changed"]] == ["c.csv"]
e.revert(U, i); d = storage.load_debate("big", i); assert rd("c.csv") == b"old" and not d["code"]["changed"] and "以外被修改" not in body(d) and "已還原所有程式變更" in body(d); p.call = fake; print("PASS Claude's scripts, revert with a file in use")

# 4d. 檔名不能用：只略過那一個，同一批其他檔案照樣寫入，錯誤也要看得懂
bad = ["a?.py", "data|x.txt", "x" * 300 + ".py", "good.py/b.py", "sub /a.txt"]
i, F, d = code(lambda cwd, q: "".join(f"<<<FILE {n}>>>\n1\n<<<END>>>\n" for n in ["good.py", *bad, "z.py"]), files={"good.py": "0\n"}, ais=("gpt", "claude", "gemini"))
assert open(os.path.join(F, "good.py")).read() == open(os.path.join(F, "z.py")).read() == "1\n" and "WinError" not in body(d) and "檔名不能用" in body(d) and "換個檔名" in str(d["code"]["skipped"]) and d["code"]["status"] != "error", (d["error"], body(d)[-600:])
for v, want in ((None, ""), (["甲", "乙", 3], "- 甲\n- 乙"), ({"a": 1}, ""), ("好", "好")): assert e.split_json("x" + J({"stance": "agree", "proposal": v}))[1]["proposal"] == want   # 不能變成「None」蓋掉完整答案
print("PASS bad file names")

# 4a. 檔案被擋下、沒存進去：不能算做好，下一次要告訴寫的人原因
def cut(cwd, q): return ("<<<FILE a.py>>>\n<<<END>>>\n" if len(H["w"]) == 1 else "<<<FILE a.py>>>\nx = 2\n<<<END>>>\n") + J({"add": [], "done": [1]})
i, F, d = code(cut, ["首頁"], files={"a.py": "x = 1\n"}, ais=("gpt", "claude")); assert len(H["w"]) == 2 and "a.py 上次沒有存進檔案" in H["w"][1][1] and "上次沒有存進檔案" not in H["w"][0][1] and d["code"]["plan"][0]["done"] and not d["code"]["skipped"], (len(H["w"]), d["code"]["plan"]); print("PASS blocked file is not counted as done")

# 4b. AI 做不到的項目（要打開瀏覽器看）：不再叫它重寫，審查的人和使用者都看得到是誰要確認
i, F, d = code(lambda cwd, q: (wr(os.path.join(cwd, "a.html"), "<h1>1</h1>\n"), "好" + J({"add": [], "done": [1, 2], "user": [3, 99, "x"]}))[1], ["首頁", "菜單", "在瀏覽器打開測試"]); c = d["code"]
assert len(H["w"]) == 1 and "[要使用者自己確認] 在瀏覽器打開測試" in H["rev"][0][1] and "請你自己打開來確認：\n- 在瀏覽器打開測試" in body(d) and "沒有回報這幾項" not in body(d) and c["status"] == "approved" and not c["plan"][2]["done"], (len(H["w"]), c["plan"])
i, F, d = code(lambda cwd, q: (wr(os.path.join(cwd, "a.html"), f"<h1>{len(H['w'])}</h1>\n"), J({"user": [1]} if len(H["w"]) == 1 else {"done": [1]}))[1], ["首頁"], review=lambda ai, q: "看" + J({"approve": "[做好了] 首頁" in q, "issues": ["首頁寫檔案就能做"]})); assert d["code"]["plan"][0]["done"] and len(H["w"]) == 2 and d["code"]["status"] == "approved" and "請你自己打開" not in body(d); print("PASS items only the user can check")   # 推給使用者的被退件：還是要做

# 5. 不能自己開檔案的 AI：沒寫完的檔案馬上補寫，不用掉審查的次數；看得到前幾批寫的內容
def gpt(cwd, q):
    if len(H["w"]) == 1: return "<<<FILE a.html>>>\n<h1>第一批的內容</h1>\n<<<END>>>\n<<<FILE b.html>>>\n<p>寫到一半" + J({"done": [1]})
    return "<<<FILE b.html>>>\n<p>好了</p>\n<<<END>>>" + J({"add": [], "done": [2]})
i, F, d = code(gpt, items[:2], ais=("gpt", "claude"), rounds=1); assert len(H["w"]) == 2 and "b.html 上次沒有寫完" in H["w"][1][1] and "第一批的內容" in H["w"][1][1] and d["code"]["status"] == "approved" and len(H["rev"]) == 1, (len(H["w"]), d["code"]["status"]); print("PASS other writers")

# 6. 分批：每批不超過上限，內容一個字都不能少
parts = [("a", "x" * 30), ("b", "行\n" * 200), ("c", "長" * 250), ("d", ""), ("e", "y")]; got = e.batches(parts, 100)
assert all(sum(len(t) for _, t in b) <= 100 for b in got) and all("".join(re.sub(r"^\+\+\+ b/\S+（接續上一批）\n", "", t) for b in got for r, t in b if r == k) == v for k, v in parts) and e.batches([], 9) == []

# 7. 變更很長：每一批都有兩個人看、每一行都有人看；退件後只重看有改的那一批；全部看完才算通過
long = lambda k, t: "".join(f"v{x} = {x}  # {t}註解註解註解\n" for x in range(k)) + f"LAST_{t} = 1\n"
def huge(cwd, q): [wr(os.path.join(cwd, f"{t}.py"), long(2500, t) + ("fixed = 1\n" if len(H["w"]) > 1 and t == "c" else "")) for t in "abc"]; return "好"
def picky(ai, q): bad = "LAST_c" in q and "fixed" not in q; return "看過" + J({"approve": not bad, "issues": ["c.py 少了 fixed"] if bad else []})
i, F, d = code(huge, review=picky, ais=("claude", "gpt", "gemini", "copilot")); first = [r for r in H["rev"] if "第一輪" not in r]; c = d["code"]
total = int(re.search(r"分成 (\d+) 批", H["rev"][0][1])[1]); one = sorted(H["rev"][:total * 2], key=lambda x: int(re.search(r"你看第 (\d+) 批", x[1])[1]))   # 每一批同時審，誰先到不一定
assert total >= 3 and [re.search(r"你看第 (\d+) 批", q)[1] for _, q in one] == [str(k // 2 + 1) for k in range(total * 2)] and len({a for a, _ in one}) == 3 and all(one[k][0] != one[k + 1][0] for k in range(0, len(one), 2))
assert all(any(f"LAST_{t} " in q for _, q in one) for t in "abc") and all(any(f"v{x} = {x}  # {t}" in q for _, q in one) for t in "abc" for x in range(0, 2500, 50))
assert len(H["w"]) == 2 and 0 < len(H["rev"]) - len(one) < len(one) and "fixed" in H["rev"][-1][1] and c["status"] == "approved" and c["unseen"] == [] and "（第 1 批）看過" in body(d), (len(one), len(H["rev"]), c["status"])
# 複審只看修正的地方：沒改的檔案和已經看過的內容不重送，但看得到上次退回什麼、寫的人怎麼說
again = H["rev"][len(one):]; assert len(again) == 3 and all("+fixed = 1" in q and "c.py 少了 fixed" in q.split("# 這是複審")[1] and "LAST_a" not in q and "- 修改 c.py" in q and "a.py" not in q.split("# 變更檔案")[1] and len(q) < 20000 for _, q in again) and "# 這是複審" not in one[0][1], [(len(q), q[-600:]) for _, q in again][:1]
# 只有兩個人審查：每一批都是這兩個人看；分小一點同時看比較快
i, F, d = code(lambda cwd, q: ([wr(os.path.join(cwd, f"{t}.py"), long(1500, t)) for t in "abc"], "好")[1]); assert len(H["rev"]) == 6 and all(len(q) < e.REVIEW_DIFF * 1.3 for _, q in H["rev"]) and all(len({a for a, q in H["rev"] if f"LAST_{t} " in q}) == 2 for t in "abc") and d["code"]["status"] == "approved", [len(q) for _, q in H["rev"]]
# 看到一半停止：不算通過
i, F, d = code(huge, review=lambda ai, q: (e.stop(H["sid"]), OK(ai, q))[1]); assert d["code"]["status"] == "stopped" and len(H["rev"]) <= e.REVIEW_PAR; print("PASS long changes fully reviewed")
# 真的發生過：一批一批排隊，審一輪要 16 分鐘。現在同時審；附加的大檔案不再每一批都整份重送
live = [0, 0]; big = [{"name": "ref.txt", "content": "參" * 150000}]
def slow(ai, q): live[0] += 1; live[1] = max(live); time.sleep(.3); live[0] -= 1; return OK(ai, q)
n[0] += 1; F = os.path.join(T, f"p{n[0]}"); os.makedirs(F); H.update(write=huge, review=slow, rev=[], w=[], items="")
i = H["sid"] = e.start(U, "做網站", F, [{"ai": a} for a in ("claude", "gemini")], {"direct": {"kind": "code", "writer": "claude", "rounds": 2}, "quota_mode": "tokens", "token_budget": 9000000, "files": big}); d = wait(i)
assert d["code"]["status"] == "approved" and 2 <= live[1] <= e.REVIEW_PAR and all(q.count("參") <= (e.REVIEW_DIFF if "你看第 1 批" in q else e.FILES_PEEK_CAP) for _, q in H["rev"]), (d["code"]["status"], live, [q.count("參") for _, q in H["rev"]])
# 同時審到一半有人額度用完：換別人把那一批看完
def gone(ai, q):
    if ai == "gpt": raise p.SlowError("等太久")
    return OK(ai, q)
i, F, d = code(huge, review=gone, ais=("claude", "gpt", "gemini", "copilot")); assert d["code"]["status"] == "approved" and "gpt" in d.get("left", {}) and {a for a, _ in H["rev"]} == {"gpt", "gemini", "copilot"}, (d["code"]["status"], d.get("left")); print("PASS parallel review")
print("ALL OK")
