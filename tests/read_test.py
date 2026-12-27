# 附專案時：AI 要求看哪裡，App 就讀給它；只讀得到專案裡的文字檔；Claude 的額度看 5 小時內，每週快用光也會停
import sys, os, time, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine as e, providers as p, storage
T = tempfile.mkdtemp(); F = os.path.join(T, "proj"); os.makedirs(os.path.join(F, "sub"))
def w(name, text):
    with open(os.path.join(F, name), "w", encoding="utf-8") as f: f.write(text)
w("a.py", "".join(f"def f{n}():\n    return SECRET_{n}\n" for n in range(1, 1001))); w(r"sub\b.js", "const go = (x) => x;\nlet y = f7();\n"); w("pic.png", "PNGDATA"); w(".env", "KEY=1")
with open(os.path.join(T, "outside.py"), "w") as f: f.write("OUTSIDE")
r = lambda x, *a: e.read_project(F, x, *a)
assert r("a.py:13-14") == ("a.py:13-14", "13| def f7():\n14|     return SECRET_7\n（這個檔案共 2000 行）")
assert r("b.js")[0] == "sub/b.js:1-2" and r("./sub\\b.js:2")[0] == "sub/b.js:2-2" and r("a.py:1-9999")[0] == f"a.py:1-{e.READ_LINES}"
assert r("?f7()")[1].splitlines() == ["a.py:13 def f7():", "sub/b.js:2 let y = f7();"] and "共 1000 處" in r("?SECRET_")[1]
for bad in ("../outside.py", os.path.join(T, "outside.py"), "pic.png", ".env", "", "?", None, {"x": 1}, "a.py:x"): assert "OUTSIDE" not in r(bad)[1] and "KEY=1" not in r(bad)[1] and r(bad)[0] in ("", "?"), (bad, r(bad))
assert len(r("a.py", 600)[1]) < 800; d = e.project_digest(F); assert "13 f7" in d and "sub\\b.js（共 2 行）" in d and "return SECRET_1" not in d; print("PASS read_project")

p.configured = lambda *a: True; p.quota_left = lambda *a, **k: None
U = {"sub": "readtest", "email": "", "name": "T", "picture": ""}; calls = []
def fake(ai, system, prompt, cfg, **k):
    calls.append((ai, system, prompt)); n = sum(a == ai for a, *_ in calls)
    if "會議書記" in system: return {"text": "【答案】結論", "in": 1, "out": 1, "cost": 0}
    text = '{"read": ["a.py:13-14", "../outside.py"]}' if n == 1 else '說明\n```json\n{"stance":"agree","proposal":"a.py:13 有錯"}\n```'
    return {"text": text, "in": 10, "out": 1, "cost": 0}
p.call = fake
def run(folder):
    calls.clear(); i = e.start(U, "找問題", folder, [{"ai": "claude"}, {"ai": "gpt"}, {"ai": "mistral"}], {"clarify": False, "max_rounds": 2})
    while i in e._running or i in e._settling: time.sleep(.02)
    d = storage.load_debate("readtest", i); assert not d["error"], d["error"]; return d
d = run(F); says = [m for m in d["messages"] if m["kind"] == "debate"]; second = lambda ai: [c for c in calls if c[0] == ai and "會議書記" not in c[1]][1]
assert all("return SECRET_7" in second(a)[2] and "outside.py：找不到" in second(a)[2] and "OUTSIDE" not in second(a)[2] for a in ("claude", "gpt", "mistral"))
assert d["reads"] == ["a.py:13-14"] and all(m["reads"] == ["a.py:13-14"] and m["tokens"] == 22 for m in says[:3]) and all(m["body"] == "說明" for m in says)
r2 = {c[0]: c[1] for c in calls if "討論出答案" in c[1] and "第一輪" not in c[1]}; assert "已經看過的程式碼" in r2["claude"] and "已經看過的程式碼" not in r2.get("mistral", "")
assert "在哪個檔案第幾行" in calls[-1][2] and "SECRET_7" not in calls[-1][2]; print("PASS discuss reads first")
d = run(""); assert not any("看專案檔案" in c[1] for c in calls) and not d["reads"] and "在哪個檔案第幾行" not in calls[-1][2]; print("PASS no project unchanged")

lim = lambda five, week: [{"label": "5 小時內", "left": five}, {"label": "每週", "left": week}]
assert p._left_of("claude", lim(83, 25)) == 83 and p.low_left["claude"] == 25 and p._left_of("gemini", [{"label": "每週", "left": 31}, {"label": "每天", "left": 9}]) == 9 and p._left_of("grok", []) is None
s = e.Session(U, "x", "", [{"ai": "claude"}, {"ai": "gpt"}], {"quota_mode": "percent"}, storage.load_config()); p.quota_left = lambda a, *x, **k: 83
s.init_quota(); assert s.over_cap(s.caps()) is None; p._left_of("claude", lim(83, 1)); hit = s.over_cap(s.caps()); assert hit[0] == "claude" and hit[2] and "每週額度只剩 1%" in hit[1], hit; print("PASS claude 5h quota")