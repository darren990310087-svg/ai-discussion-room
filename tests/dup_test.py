"""同樣的內容不要重複讀、重複送；檔案一改就要讀到新的。全部用假的 AI。"""
import builtins, json, os, sys, tempfile, time
T = tempfile.mkdtemp(); os.environ["APPDATA"] = T; sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine as e, providers as p, storage
u = e.unread_parts
assert u("a.py:1-100", []) == ["a.py:1-100"] and u("a.py:1-100", ["a.py:1-100"]) == [] and u("a.py:10-20", ["a.py:1-100"]) == []
assert u("a.py:1-100", ["a.py:40-60"]) == ["a.py:1-39", "a.py:61-100"] and u("a.py:1-100", ["b.py:1-100", "?x"]) == ["a.py:1-100"]
assert u("a.py:1-100", ["a.py:1-50", "a.py:51-100"]) == [] and u("?x", ["?x"]) == [] and u("?x", ["?y"]) == ["?x"]; print("PASS only the unread lines")

F = tempfile.mkdtemp(); path = os.path.join(F, "m.py")
def put(name, text, age=999):
    with open(os.path.join(F, name), "w", encoding="utf-8", newline="") as f: f.write(text)
    t = time.time() - age; os.utime(os.path.join(F, name), (t, t))
put("m.py", "".join(f"x{n} = {n}\n" for n in range(1, 301)))
opened = []; real = builtins.open
builtins.open = lambda f, *a, **k: (opened.append(f) if f == path and not a[:1] == ("w",) else None, real(f, *a, **k))[1]
for _ in range(5): e._lines(path); e.snapshot(F)
assert len(opened) == 2, len(opened)
e.snapshot(F, fresh=True); assert len(opened) == 3   # 備份一定讀真正的硬碟
put("m.py", "new = 1\n", 500); assert e._lines(path) == ["new = 1"] and e.snapshot(F)["m.py"] == "new = 1\n"
for n in range(4): put("m.py", f"v = {n}\n", 0); assert e._lines(path) == [f"v = {n}"], n   # 剛改過：同樣大小也不能拿舊的
print("PASS file read once, changes always seen")

put("CLAUDE.md", "規則甲_只當規則"); put("AGENTS.md", "規則乙_沒有當規則"); d = e.project_digest(F)
assert "規則甲_只當規則" not in d and "規則乙_沒有當規則" in d and "規則甲_只當規則" in e.load_rules(F)["content"]; print("PASS rules file sent once, the other one kept")

put("m.py", "".join(f"UNIQ_{n} = {n}\n" for n in range(1, 301))); os.remove(os.path.join(F, "CLAUDE.md")); os.remove(os.path.join(F, "AGENTS.md"))
p.configured = lambda *a: True; p.quota_left = lambda *a, **k: 80; calls = []
def fake(ai, system, prompt, cfg, **k):
    if "會議書記" in system: return {"text": "【答案】結論", "in": 1, "out": 1, "cost": 0}
    calls.append((ai, system + prompt)); rnd = 1 if "第 " not in prompt else int(prompt.split("第 ")[-1].split("/")[0])
    read = {1: ["m.py:200-210"], 2: ["m.py:205-215"]}.get(rnd)
    t = {"read": read} if read and "不能再看檔案" not in prompt and "你要看的 m.py" not in prompt else {
        "stance": "disagree", "proposal": f"{ai}{rnd}", "claims": [{"text": "a", "source": "使用者", "quote": "UNIQ_214 = 214"}] if rnd == 3 else []}
    return {"text": "好\n```json\n" + json.dumps(t, ensure_ascii=False) + "\n```", "in": 1, "out": 1, "cost": 0}
p.call = fake; U = {"sub": "dup", "email": "", "name": "", "picture": ""}
i = e.start(U, "找問題", F, [{"ai": "claude"}, {"ai": "mistral"}], {"clarify": False, "max_rounds": 3, "quota_mode": "tokens"})
while i in e._running or i in e._settling: time.sleep(.02)
d = storage.load_debate("dup", i); m = [(x["agent"], x["round"], x["reads"]) for x in d["messages"] if x["kind"] == "debate"]
assert ("claude", 2, ["m.py:211-215"]) in m, m
assert ("mistral", 2, ["m.py:211-215"]) in m, m
last = [x for x in calls if "第 3/3 輪" in x[1] and x[0] == "mistral"]; assert len(last) == 1 and all("UNIQ_214 = 214" in x[1] for x in last), [(a, len(b)) for a, b in last]   # 第三輪：之前看過的已經附上，一次就答完
assert all(c["ok"] for x in d["messages"] if x["kind"] == "debate" and x["round"] == 3 for c in x["claims"]); print("PASS earlier reads are carried, not asked for again")

opened.clear(); f0 = builtins.open; n = []; builtins.open = lambda f, *a, **k: (n.append(f), f0(f, *a, **k))[1]
storage.list_debates("dup"); n.clear(); assert storage.list_debates("dup")[0]["topic"] == "找問題" and not n
d["topic"] = "改過了"; storage.save_debate("dup", d); assert storage.list_debates("dup")[0]["topic"] == "改過了"; print("PASS history list not re-read")

# 畫面讀紀錄的同時存檔：Windows 不准替換正在讀的檔案，存檔不能因此失敗
import threading
big = {"id": "race", "topic": "t", "status": "running", "created": 1, "messages": [{"body": "字" * 3000}] * 300}; storage.save_debate("dup", big); errs, done = [], [False]
def rd():
    while not done[0]:
        try: storage.load_debate("dup", "race"); storage.list_debates("dup")
        except Exception as x: errs.append(repr(x))
th = [threading.Thread(target=rd) for _ in range(3)]; [t.start() for t in th]
try:
    for _ in range(60): storage.save_debate("dup", big)
finally: done[0] = True; [t.join() for t in th]
assert not errs, errs[:3]; print("PASS save while reading")
# 壞掉的紀錄：清單裡看得到、打開有說明、刪得掉
open(os.path.join(storage.user_dir("dup"), "broken.json"), "w").write("{壞")
row = [x for x in storage.list_debates("dup") if x["id"] == "broken"]; assert row and "讀不到" in row[0]["topic"], row
try: storage.load_debate("dup", "broken"); raise SystemExit("FAIL")
except ValueError as x: assert "壞掉" in str(x)
storage.delete_debate("dup", "broken"); assert not [x for x in storage.list_debates("dup") if x["id"] == "broken"]; print("PASS broken record listed")

# 畫面在讀的同時刪除
done[0] = False; errs.clear(); th = [threading.Thread(target=rd) for _ in range(3)]; [t.start() for t in th]
try:
    for _ in range(40): storage.save_debate("dup", big); time.sleep(.003); storage.delete_debate("dup", "race")
finally: done[0] = True; [t.join() for t in th]
assert not errs and not os.path.exists(os.path.join(storage.user_dir("dup"), "race.json")), errs[:3]; print("PASS delete while reading")

# Claude 不記得前幾輪看過的：只告訴它看過哪裡（不附內容，背景也不變）；它真的要再看還是給
s = e.Session(U, "x", F, [{"ai": "claude"}, {"ai": "gpt"}, {"ai": "mistral"}], {}, storage.load_config()); s.data["reads"] = ["m.py:1-20"]
for a, x in (("claude", "m.py:10-60"), ("gpt", "m.py:70-80"), ("mistral", "m.py:90-95")): s.data["messages"].append({"agent": a, "kind": "debate", "round": 2, "stance": "disagree", "body": "b", "proposal": "p", "claims": [], "reads": [x]})
bg0 = s.debate_system("claude", "T"); k, t = s.carried("claude"); assert k == [] and "m.py:21-60" in t and "UNIQ" not in t and len(t) < 200 and "70-80" not in t and s.debate_system("claude", "T") == bg0, t
assert s.carried("gpt") == ([], "") and "UNIQ_90" in s.carried("mistral")[1]; print("PASS claude told what it already read")
# 同一次審查裡，重疊的行數只給一次
rv, C2 = [], tempfile.mkdtemp(); open(os.path.join(C2, "big.py"), "w", encoding="utf-8").write("".join(f"R_{n} = {n}\n" for n in range(1, 101)))
def rfake(ai, system, prompt, cfg, **k):
    if "程式碼審查" in system:
        rv.append(prompt); t = '{"read": ["big.py:1-30"]}' if len(rv) == 1 else '{"read": ["big.py:20-40", "big.py:5-9"]}' if len(rv) == 2 else '{"approve": true, "issues": []}'
        return {"text": "```json\n" + t + "\n```", "in": 1, "out": 1, "cost": 0}
    return {"text": "<<<FILE z.py>>>\nq = 1\n<<<END>>>\n好" if "實際修改" in system else '好\n```json\n{"stance":"agree","proposal":"同樣"}\n```', "in": 1, "out": 1, "cost": 0}
p.call = rfake; i = e.start(U, "題", C2, [{"ai": "gpt"}, {"ai": "mistral"}], {"clarify": False, "max_rounds": 1, "quota_mode": "tokens"})
def fin(i):
    while i in e._running or i in e._settling: time.sleep(.02)
    return storage.load_debate("dup", i)
fin(i); e.start_coding(U, i, C2, "gpt", 1, 300000); d = fin(i); got = rv[2].split("### 你要看的 big.py:1-30")[1]; assert len(rv) == 3 and got.count("25| R_25 ") == 1 and got.count("7| R_7 ") == 1 and "35| R_35 " in got, got[:300]
assert [m["reads"] for m in d["messages"] if m["kind"] == "review"] == [["big.py:1-30", "big.py:31-40"]]; print("PASS review reads each line once")
