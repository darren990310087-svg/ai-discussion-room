import os, sys, tempfile, time, re, json, subprocess, threading
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"])
sys.path.insert(0, r"C:\claude\AI討論\app")
import storage, providers, engine, websearch
assert storage.APP_DIR.startswith(T)
U = {"sub": "t", "email": "", "name": "t", "picture": ""}
providers.configured = lambda *a: True; providers.quota_left = lambda *a, **k: None
slowly = {}; lock, live, peak, log, fail, merged, simple = threading.Lock(), [0], {}, [], {}, [True], [False]
def fake(ai, system, prompt, cfg, timeout=0, **k):
    ph = "analysis" if "釐清需求" in system else "open" if "階段的第一輪" in system else "debate" if "討論出答案" in system else "merge" if "合併成一份" in prompt else "final"
    with lock: live[0] += 1; peak[ph] = max(peak.get(ph, 0), live[0]); log.append((ph, ai, prompt, timeout))
    time.sleep(slowly.get(ai, .5))
    with lock: live[0] -= 1
    if fail.get((ph, ai)): raise fail.pop((ph, ai))
    if ph == "merge" and not merged[0]: raise providers.ProviderError("x")
    q = '"simple":true,"questions":[]' if simple[0] else '"questions":[{"q":"問%s"},{"q":"共同"}]' % ai
    b = {"analysis": '分析%s\n```json\n{"needs_code":false,%s,"search":["%s甲","%s乙"]}\n```' % (ai, q, ai, ai), "merge": '```json\n{"questions":[{"q":"合併題"}]}\n```',
         "open": '論點%s\n```json\n{"stance":"agree","proposal":"%s的答案"}\n```' % (ai, ai), "debate": '好\n```json\n{"stance":"agree","proposal":"claude的答案"}\n```', "final": "結論"}[ph]
    return {"text": b, "in": 1, "out": 1, "cost": 0}
providers.call = fake
def wait(i):
    e = time.time() + 60
    while (i in engine._running or i in engine._settling) and time.time() < e: time.sleep(.02)
    assert i not in engine._running; return storage.load_debate("t", i)
def new(ais, **o):
    log.clear(); peak.clear()
    return engine.start(U, "題目", "", [{"ai": a} for a in ais], {"quota_mode": "tokens", "token_budget": 100000, **o})
A3 = ["claude", "gpt", "gemini"]; of = lambda d, k: [m["agent"] for m in d["messages"] if m["kind"] == k]
# 1 同時分析、合併問題、第一輪同時提案且互相看不到、第一輪不會直接算共識
i = new(A3); d = wait(i); assert peak["analysis"] == 3 and of(d, "analysis") == A3 and [q["q"] for q in d["questions"]] == ["合併題"], (peak, d["questions"])
engine.answer(U, i, [], True); d = wait(i); assert peak["open"] == 3 and of(d, "debate")[:3] == A3 and d["status"] == "consensus"
assert all("論點" not in p for ph, a, p, t in log if ph == "open") and "論點gpt" in [p for ph, a, p, t in log if ph == "debate"][0]
assert [m["stance"] for m in d["messages"] if m["kind"] == "debate"][:3] == ["open"] * 3 and any(ph == "debate" for ph, *_ in log); print("PASS parallel")
# 1b 先答完的馬上不再亮，不用等前面的人；答案還是照順序放
slowly.update(claude=1.2, gpt=.2, gemini=.7); i = new(A3, clarify=False); s, seen = engine._running[i], []; end = time.time() + 5
while len(of(s.data, "debate")) < 3 and time.time() < end:
    if s.data["phase_ai"] and (not seen or seen[-1] != s.data["phase_ai"]): seen.append(s.data["phase_ai"])
    time.sleep(.01)
d = wait(i); slowly.clear(); assert seen[:3] == ["claude,gpt,gemini", "claude,gemini", "claude"] and of(d, "debate")[:3] == A3, seen; print("PASS finished AIs stop glowing")
# 1c 整個案子的時間：分析和討論都算，等使用者回答的時間不算
i = new(A3); d = wait(i); a = d["ran"][0]; assert .9 < a < 10, a; time.sleep(1.5); t = time.time(); engine.answer(U, i, [], True); d = wait(i)
assert 1 < d["ran"][0] - a <= time.time() - t + .1, (a, d["ran"]); print("PASS whole running time")
# 2 合併失敗 → 原本清單去重
merged[0] = False; d = wait(new(A3)); assert [q["q"] for q in d["questions"]] == ["問claude", "共同", "問gpt", "問gemini"]; merged[0] = True; print("PASS merge fallback")
# 3 太慢：三個就退出繼續；只剩一個答完也照樣給答案並標明；沒有人答完才報錯。其他錯誤重試只補沒講完的
slow = providers.SlowError("逾時"); fail[("open", "gemini")] = slow; d = wait(new(A3, clarify=False)); assert list(d["left"]) == ["gemini"] and "等了 4 分鐘還沒答完" in d["left"]["gemini"] and d["status"] == "consensus"
assert {t for ph, a, p, t in log if ph == "open"} == {240} and {t for ph, a, p, t in log if ph == "debate"} == {480}
fail[("debate", "claude")] = slow; d = wait(new(A3, clarify=False)); assert list(d["left"]) == ["claude"] and d["stage"] == "done"
for late, who in ((("claude",), ["claude", "gpt"]), (("claude", "gpt"), A3), (("gpt", "gemini"), A3)):   # 答完的人排在前面、後面都要行
    fail.update({("open", a): slow for a in late}); d = wait(new(who, clarify=False)); ok = [a for a in who if a not in late]
    assert d["stage"] == "done" and d["status"] == "limit" and of(d, "debate") == ok and list(d["left"]) == list(late) and d["final"]["alone"] and d["final"]["text"] and not d["error"], (late, d["status"], d["error"], d["left"])
    assert len(late) == 1 or all("等了 4 分鐘" in w for w in d["left"].values()), d["left"]
fail.update({("open", a): slow for a in A3}); d = wait(new(A3, clarify=False)); assert d["status"] == "error" and not of(d, "debate"); fail.clear()
assert not wait(new(A3, clarify=False))["final"]["alone"]; print("PASS one answer is still an answer")
fail[("open", "claude")] = providers.ProviderError("壞了"); j = new(["claude", "gpt"], clarify=False); d = wait(j); assert d["status"] == "error" and d["error_ai"] == "claude" and of(d, "debate") == ["gpt"] and not d["left"]
log.clear(); engine.retry(U, j); d = wait(j); assert [a for ph, a, *_ in log if ph == "open"] == ["claude"] and d["stage"] == "done"; print("PASS slow")
# 4 分析出錯後手動退出：剩下的人都分析過了，直接往下走
fail[("analysis", "gpt")] = providers.ProviderError("壞了"); i = new(A3); d = wait(i); assert d["status"] == "error" and of(d, "analysis") == ["claude", "gemini"]
engine.drop_ai(U, i, "gpt"); d = wait(i); assert d["stage"] == "awaiting_user"; print("PASS drop in analysis")
# 5 大家都覺得簡單 → 不問；查資料合成一次、輪流取、最多 4 個；沒查到要講
simple[0] = True; asked = []
websearch.available = lambda: True
websearch.search = lambda qs, **k: asked.append(qs) or {"ok": True, "results": [{"q": q, "hits": [], "error": "沒有找到相關的網頁"} for q in qs]}
d = wait(new(A3, web=True, web_engine="ego")); assert asked == [["claude甲", "gpt甲", "gemini甲", "claude乙"]] and d["max_rounds"] <= 2 and d["stage"] == "done", asked
assert "沒有查到相關資料" in [p for ph, a, p, t in log if ph == "open"][0] and next(m for m in d["messages"] if m["kind"] == "web")["by"] == "claude,gpt,gemini"; print("PASS search merged")
# 6 停止
simple[0] = False; i = new(A3); time.sleep(.05); engine.stop(i); d = wait(i); assert d["status"] == "stopped"; print("PASS stop")
# 7 搜尋結果篩選（直接跑 ego_search.mjs 裡的函式）
src = open(r"C:\claude\AI討論\app\ego_search.mjs", encoding="utf-8").read(); part = src[src.index("const BLOCK_HOST"):src.index("const out =")]
js = part + r'''
const T=(q,title,snippet="",url="https://a.com/")=>relevant(q,`${title} ${snippet} ${url}`);
console.log(JSON.stringify([T("VALORANT pro players average eDPI","歌喉讚 - 維基百科"),T("VALORANT deathmatch match length minutes","AV在線看"),T("VALORANT deathmatch length","Deathmatch - VALORANT Wiki"),T("台北 天氣","台北市今日天氣預報"),T("急停射擊技巧","特戰急停射擊教學"),T("Python","Python 官方網站"),T("量子力學","家常菜食譜"),T("台灣 2026 基本工資","2026 台灣旅遊行程"),T("台灣 2026 基本工資","台灣基本工資調漲"),T("go 語言","mango 芒果"),T("site:github.com/a/b Linguist 語言","Linguist 語言百分比"),T("GitHub Linguist 語言百分比 按位元組計算 官方說明","github-linguist/linguist: Language Savant"),
safeUrl("https://jable.tv/x"),safeUrl("https://www.essex.ac.uk/"),safeUrl("https://javascript.info/"),safeUrl("https://a.xxx/"),safeUrl("http://192.168.0.1/")]));'''
f = os.path.join(T, "t.mjs"); open(f, "w", encoding="utf-8").write(js)
got = json.loads(subprocess.run(["node", f], capture_output=True, text=True, encoding="utf-8").stdout)
assert got == [False, False, True, True, True, True, False, False, True, False, True, True, False, True, True, False, False], got; print("PASS filter")
# 8 打開後才發現不相干、或讀不到：用候補補上，都不行就說清楚
fake = r"""
const PAGE = { "https://a.tw/1": "這是購物網站首頁".repeat(50), "https://a.tw/2": "", "https://a.tw/3": "基本工資 台灣 調整".repeat(50), "https://a.tw/4": "台灣的基本工資".repeat(50), "https://b.tw/1": "請先登入", "https://c.tw/1": "" };
const HITS = { "台灣 基本工資": [1, 2, 3, 4].map((n) => `https://a.tw/${n}`), "貓咪 飼料": ["https://b.tw/1"], "手機 電池": ["https://c.tw/1"] }, opened = [];
const newPage = () => { let at = "about:blank"; return { cdp: async () => ({ targetInfo: {} }), url: async () => at, goto: async (u) => { at = u; if (!u.includes("bing")) opened.push(u); },
  evaluate: async () => { if (!at.includes("bing")) return PAGE[at]; const q = new URL(at).searchParams.get("q"); return HITS[q].map((url) => ({ title: q, url, snippet: q })); } }; };
const profiles = async () => [], createTaskSpace = async () => ({ page: newPage, newPage: async () => newPage(), finish: async () => console.log(JSON.stringify(opened.sort())) });
const job = { queries: Object.keys(HITS), space: "t", per_query: 2, chars: 100 };
"""
open(f, "w", encoding="utf-8").write(fake + src)
lines = subprocess.run(["node", f], capture_output=True, text=True, encoding="utf-8").stdout.splitlines(); r = json.loads(lines[1].split("@@EGO_RESULT@@")[1])["results"]
assert [[h["url"][-4:] for h in x["hits"]] for x in r] == [["tw/3", "tw/4"], [], ["tw/1"]] and "無關" in r[1]["error"] and "error" not in r[2] and all(len(h["text"]) <= 100 for x in r for h in x["hits"]), r
assert len(json.loads(lines[0])) == 6; print("PASS off-topic pages replaced")
print("ALL OK")
# 8 暫停：正在講的講完就停在原地，不再叫 AI、時間不算；繼續從原地接著跑；暫停中也能停止
def until(f):
    e = time.time() + 20
    while not f() and time.time() < e: time.sleep(.02)
    assert f()
i = new(A3, clarify=False); s = engine._running[i]; until(lambda: len(log) == 3); engine.pause(i, True); engine.pause(i, True); until(lambda: len(of(s.data, "debate")) == 3); time.sleep(1)
n, ran = len(log), s.data["ran"]; time.sleep(1); assert n == len(log) == 3 and s.data["paused"] and s.data["ran"] == ran and ran[1] == 0 and storage.load_debate("t", i)["paused"], (n, len(log), ran)
engine.pause(i, False); d = wait(i); assert d["status"] == "consensus" and len(of(d, "debate")) > 3 and ran[0] < d["ran"][0] < ran[0] + 8 and not d["paused"], d["ran"]
try: engine.pause(i, True); assert 0
except ValueError as x: assert "已經停下來" in str(x)
i = new(A3, clarify=False); s = engine._running[i]; until(lambda: len(log) == 3); engine.pause(i, True); until(lambda: len(of(s.data, "debate")) == 3); time.sleep(.5); engine.stop(i); d = wait(i)
assert d["status"] == "stopped" and d["stage"] == "done" and not d["error"] and [x[0] for x in log if x[0] != "final"] == ["open"] * 3, (d["status"], d["error"], [x[:2] for x in log]); print("PASS pause")
