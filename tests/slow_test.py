"""寫程式的審查、做文件時，有一個 AI 逾時或額度用完：讓它退出、其他人接著做；沒有人審過就不能算通過。AI 都是假的。"""
import json, os, sys, tempfile, time
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"]); sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine as e, office, providers, storage
assert storage.APP_DIR.startswith(T); e.documents_dir = lambda: os.path.join(T, "docs")
def png(svg, path, bg=""):
    with open(path, "wb") as f: f.write(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + (1200).to_bytes(4, "big") + (900).to_bytes(4, "big"))
office.png = png; providers.configured = lambda *a: True; providers.quota_left = lambda *a, **k: None
U = {"sub": "t", "email": "", "name": "t", "picture": ""}; calls, bad = [], {}
def J(o): return f"說明\n```json\n{json.dumps(o, ensure_ascii=False)}\n```"
DECK = J({"title": "標題", "pages": [{"title": "甲", "points": ["一"], "text": "講稿", "image": "圖一"}, {"title": "乙", "points": ["二"], "text": "講稿", "image": "圖二"}]})
def fake(ai, system, prompt, cfg, **k):
    t = next((v for w, v in {"你負責文案": "copy", "你負責排版": "layout", "你負責圖片": "image", "現在是審稿": "docrev", "程式碼審查": "review", "實際修改專案程式碼": "code"}.items() if w in system), "other"); calls.append((t, ai))
    if (t, ai) in bad: raise bad[t, ai]
    return {"text": {"copy": DECK, "layout": J({"pages": ["image_left", "image_right"]}), "image": "圖\n" + "".join(f"<<<FILE 圖{n}.svg>>>\n<svg><text>字</text></svg>\n<<<END>>>\n" for n in (1, 2)),
                     "docrev": J({"approve": True, "issues": []}), "review": J({"approve": True, "issues": []}), "code": "好\n<<<FILE a.py>>>\nx = 1\n<<<END>>>", "other": "?"}[t], "in": 5, "out": 5, "cost": 0}
providers.call = fake
def run(ais, direct, folder="", **opts):
    calls.clear(); i = e.start(U, "做東西", folder, [{"ai": a} for a in ais], {"direct": direct, **opts}); end = time.time() + 30
    while (i in e._running or i in e._settling) and time.time() < end: time.sleep(.02)
    assert i not in e._running; d = storage.load_debate("t", i); return d, d["code"]
slow, empty = providers.SlowError("回應逾時"), providers.QuotaError("額度用完了")
three = ("claude", "gpt", "gemini"); DOC = {"kind": "doc", "kinds": ["pptx"], "rounds": 1, "roles": {"copy": "claude", "layout": "claude", "image": "gpt"}}

# 做文件：畫圖的人逾時 → 換人畫，圖不能少
bad[("image", "gpt")] = slow; d, c = run(three, DOC)
assert c["status"] == "approved" and not d["error"] and list(d["left"]) == ["gpt"] and len(c["doc"]["images"]) == 2 and ("image", "claude") in calls, (c["status"], d["error"], calls)
assert any("等了 5 分鐘還沒答完" in m["body"] for m in d["messages"] if m["agent"] == "system"); print("PASS doc job handed over")
# 唯一閒著的審稿人逾時：不能沒人審就算通過，改由其他人互相審
bad.clear(); bad[("docrev", "gemini")] = slow; d, c = run(three, DOC)
assert c["status"] == "approved" and {("docrev", "claude"), ("docrev", "gpt")} <= set(calls) and list(d["left"]) == ["gemini"], (c["status"], d["error"], calls); print("PASS doc review handed over")
# 審稿人因為上限先退出（不是逾時）也一樣
bad.clear(); d, c = run(three, {**DOC, "caps": {"claude": {"tok": 90000}, "gpt": {"tok": 90000}, "gemini": {"tok": 10000}}}, drop_on_limit=True); assert c["status"] == "approved", (c["status"], d["error"])
# 寫程式：審查的人逾時或額度用完 → 其他人審完就好
F = os.path.join(T, "proj"); os.makedirs(F); CODE = {"kind": "code", "writer": "gpt", "rounds": 1}
for x, opts in ((slow, {}), (empty, {"drop_on_limit": True})):
    bad.clear(); bad[("review", "claude")] = x; open(os.path.join(F, "a.py"), "w").close(); d, c = run(three, CODE, F, **opts)
    assert c["status"] == "approved" and not d["error"] and ("review", "gemini") in calls and list(d["left"]) == ["claude"], (c["status"], d["error"], calls)
print("PASS code review")
# 只剩兩個 AI：不能少人，照樣停下來報錯，可以重試
bad.clear(); bad[("review", "gemini")] = slow; open(os.path.join(F, "a.py"), "w").close(); d, c = run(("gpt", "gemini"), CODE, F); assert c["status"] == "error" and "逾時" in d["error"] and not d.get("left"), (c["status"], d["error"])
bad.clear(); bad[("docrev", "gpt")] = empty; d, c = run(("claude", "gpt"), DOC, drop_on_limit=True); assert c["status"] == "error" and not d.get("left"), (c["status"], d.get("left")); print("PASS two AIs still stop")

# 圖裡的字超出或疊在一起：退回重畫，最多兩次，帶著問題和上次的圖；還是不行就照用並告訴使用者
bad.clear(); seen = []; real = providers.call
def spy(ai, system, prompt, cfg, **k): seen.append(prompt); return real(ai, system, prompt, cfg, **k)
providers.call = spy
for times in (1, 9):
    left = [times]; seen.clear()
    def png2(svg, path, bg=""):
        png(svg, path); left[0] -= 1; return ["「字」超出畫面"] if left[0] >= 0 else []
    office.png = png2; d, c = run(three, DOC); ask = [p for (t, _), p in zip(calls, seen) if t == "image"]
    assert len(ask) == (2 if times == 1 else 3) and "「字」超出畫面" in ask[1] and "頁上次的圖\n<svg" in ask[1] and "上次的圖" not in ask[0] and c["status"] == "approved" and len(c["doc"]["images"]) == 2, (times, len(ask), c["status"])
    assert any("請自己看一下" in m["body"] for m in d["messages"] if m["agent"] == "system") == (times == 9), times
# 重畫後問題變多：留上一張，也只回報上一張的問題
seq = [["甲"], [], ["甲", "乙"], [], ["甲", "乙"], []]
def png3(svg, path, bg=""): png(svg, path); return seq.pop(0)
office.png = png3; d, c = run(three, DOC); note = [m["body"] for m in d["messages"] if "請自己看一下" in m["body"]]
assert not seq and len(note) == 1 and "甲" in note[0] and "乙" not in note[0] and not [f for f in os.listdir(os.path.join(c["folder"], "圖片")) if f.endswith(".new")], (note, seq)
print("PASS bad pictures redrawn, better one kept")
