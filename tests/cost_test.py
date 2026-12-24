"""額度測試：量每個 AI 實際「要重新計算」多少字，超過預算就失敗（package.ps1 會因此拒絕打包）。
由來：v1.0.26 把大檔案改成每輪整份重送，沒量過用量就發布，一場討論吃掉兩百多萬 tokens。
在最底層攔截，不呼叫真的 AI；快取行為照實測模擬：Claude 整段系統提示相同才便宜、ChatGPT 接續同一段對話才便宜、Gemini / Grok 沒有。"""
import collections, json, os, subprocess, sys, tempfile, time
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"])
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import storage, providers, engine
assert storage.APP_DIR.startswith(T)
for ai, fn, exe in (("claude", "find_claude", "claude"), ("gpt", "find_codex", "codex"), ("gemini", "find_agy", "agy"), ("grok", "find_grok", "grok")):
    find = lambda p="", exe=exe: rf"C:\x\{exe}.exe"
    setattr(providers, fn, find); providers.CLI[ai]["find"] = find
providers.configured = lambda *a, **k: True; providers.quota_left = lambda *a, **k: 90
WHO = {"claude": "claude", "codex": "gpt", "agy": "gemini", "grok": "grok"}
SIZE = 150_000; TOK = 0.7   # 1 字大約 0.7 token
rows, cached, cum, stage, broken, writes, n_read = [], set(), [0, 0], [""], [False], [0], [0]


def ex(args, cancel=None, timeout=420, input=None, cwd=None, stdin=None, env=None):
    ai, system, sent = os.path.basename(args[0])[:-4], "", input or ""
    if "--system-prompt-file" in args:
        with open(args[args.index("--system-prompt-file") + 1], encoding="utf-8") as f: system = f.read()
    elif "--system-prompt" in args: system = args[args.index("--system-prompt") + 1]
    if ai in ("agy", "grok"):
        f = os.path.join(cwd, "prompt.txt"); sent = open(f, encoding="utf-8").read() if os.path.exists(f) else args[args.index("-p") + 1]
    hit = system in cached and not broken[0]; cached.add(system)
    fresh = len(sent) + (0 if hit else len(system)); whole = (sent + ("" if hit else system)).count("FILEBODY") > SIZE // 200
    if broken[0] and "resume" in args: fresh += SIZE; whole = True
    rows.append((stage[0], WHO[ai], fresh, whole)); both = system + sent; tin = int(fresh * TOK)
    if "負責實際修改" in both: writes[0] += 1
    if "FILE 相對路徑" in both: text = "<<<FILE out.txt>>>\nvar a = %d;\n<<<END>>>\n改好了" % writes[0]
    elif "【看專案檔案】" in both and "不能再看檔案" not in both: n_read[0] += 1; text = '```json\n{"read": ["big.py:%d-%d"]}\n```' % (n_read[0] * 300, n_read[0] * 300 + 299)
    elif '"approve"' in both: text = '有問題\n```json\n{"approve": false, "issues": ["再改一下"]}\n```'
    else: text = '論點\n```json\n{"stance":"disagree","proposal":"%s","questions":[]}\n```' % os.urandom(24).hex()
    if "acceptEdits" in args:
        with open(os.path.join(cwd, "out.txt"), "w") as f: f.write("var a = %d;" % writes[0])
    if ai == "claude": out = json.dumps({"result": text, "usage": {"input_tokens": tin, "output_tokens": 50}})
    elif ai == "codex":
        with open(args[args.index("-o") + 1], "w", encoding="utf-8") as f: f.write(text)
        cum[0] = tin + (cum[0] if "resume" in args else 0)
        out = '{"type":"thread.started","thread_id":"T"}\n' + json.dumps({"type": "turn.completed", "usage": {"input_tokens": cum[0], "output_tokens": 50}})
    elif ai == "agy": out = json.dumps({"response": text, "status": "SUCCESS", "usage": {"input_tokens": tin, "output_tokens": 50}})
    else: out = text
    return subprocess.CompletedProcess(args, 0, out, "")


providers._exec = ex
U = {"sub": "t", "email": "", "name": "t", "picture": ""}
FILE = [{"name": "a.html", "content": ("FILEBODY" + "檔" * 92) * (SIZE // 100), "truncated": False}]


def run(name, ais, rounds, files=FILE, **opts):
    stage[0] = name; i = engine.start(U, name, "", [{"ai": a} for a in ais], {"clarify": True, "max_rounds": rounds, "files": files, **opts}); return wait(i)


def wait(i):
    end = time.time() + 60
    while (i in engine._running or i in engine._settling) and time.time() < end: time.sleep(.02)
    d = storage.load_debate("t", i); assert i not in engine._running and not d.get("error"), d.get("error"); return d


def used(name):
    out = collections.defaultdict(lambda: [0, 0])
    for s, ai, n, whole in rows:
        if s == name: out[ai][0] += n; out[ai][1] += whole
    return out


# 1 大檔案討論 12 輪：Claude、ChatGPT 每人整份只算一次（ChatGPT 滿 10 次會換一段新對話，多一次）
d = run("討論", ("claude", "gpt"), 8); engine.extend(U, d["id"], {}, 4); d = wait(d["id"]); u = used("討論"); print({a: tuple(v) for a, v in u.items()})
assert len(engine.Session.from_data(U, d, storage.load_config()).debate_msgs()) == 24, "正常情況不能誤停"
assert u["claude"][1] == 1 and u["claude"][0] < SIZE * 2 and u["gpt"][1] == 2 and u["gpt"][0] < SIZE * 3, u; print("PASS debate budget")
# 2 寫程式：寫的人每次修正不能再整份重送
for w in ("claude", "gpt"):
    n = f"{w} 寫"; stage[0] = n; p = os.path.join(T, w); os.makedirs(p); before = writes[0]
    engine.start_coding(U, d["id"], p, w, 3, 250000); c = wait(d["id"]); u = used(n); print(n, {a: tuple(v) for a, v in u.items()})
    assert writes[0] - before == 3 and u[w][1] <= 1 and u[w][0] < SIZE * 1.6, u
print("PASS coding budget")
# 3 四個 AI：沒有快取的 Gemini / Grok 第二次整份重算後就先退出，其他人把討論做完
providers.quota_left = lambda *a, **k: 84 if any(r[0] == stage[0] for r in rows) else 90   # 真的會用掉額度：一說話就少 6%（上限 10%）
d = run("四個", ("claude", "gpt", "gemini", "grok"), 5); u = used("四個"); print({a: tuple(v) for a, v in u.items()})
assert set(d["left"]) == {"gemini", "grok"} and u["gemini"][1] == u["grok"][1] == 2 and "整份資料" in d["left"]["grok"]
assert max(m["round"] for m in d["messages"] if m["kind"] == "debate" and m["agent"] == "claude") == 5; print("PASS drop costly")
# 4 快取整個失效（就是 v1.0.26 的情況）：第二輪一抓到就停，說明原因；使用者看過還要繼續就照做，不再攔
broken[0] = True; d = run("失效", ("claude", "gpt"), 12); u = used("失效"); print({a: tuple(v) for a, v in u.items()})
assert d["status"] == "limit" and "整份資料" in d["final"]["reason"] and u["claude"][1] + u["gpt"][1] <= 4, (d["status"], u)
n = len([m for m in d["messages"] if m["kind"] == "debate"]); engine.extend(U, d["id"], {}, 3); d = wait(d["id"])
assert len([m for m in d["messages"] if m["kind"] == "debate"]) > n; print("PASS broken cache stops")
providers.quota_left = lambda *a, **k: 90
# 5 用真實紀錄的數字回測：上次出錯的那場要抓到，正常的不能誤報
def trips(bg, nums):
    s = engine.Session(U, "x", "", [{"ai": "claude"}, {"ai": "gpt"}], {}, storage.load_config())
    for k in nums: s.watch_waste("claude", "背" * bg, k * 1000)
    return bool(s.data.get("waste"))
assert trips(170_000, [126, 127]) and trips(170_000, [94, 96]) and not trips(60_000, [34, 29, 33]) and not trips(17_000, [10, 23, 21, 21]) and not trips(170_000, [126, 16, 12]); print("PASS backtest")
# 5b 看得到真正的 %、還用不到上限一半：只提醒，不請出去；用到一半以上，或查不到 %，照樣退出
def kept(used, mode="percent", miss=None):
    s = engine.Session(U, "x", "", [{"ai": a, "cap_pct": 10} for a in ("claude", "gpt", "gemini")], {"quota_mode": mode, "drop_on_limit": True}, storage.load_config()); s.save = lambda *a, **k: None; s.over_all = lambda *a: iter(())
    s.data["quota"]["miss"] = miss or {}; s.data["quota"]["used"] = {} if used is None else {"gpt": used}; s.data["waste"] = {"gpt": "ChatGPT 每次發言都重新計算整份資料（這次約 41,149 tokens），繼續下去會很快用光額度"}
    assert not s.budget_hit() and "waste" not in s.data; return "gpt" in s.ais(), s.data["messages"][-1]["body"]
assert kept(1)[0] and "只用掉 1%（上限 10%）" in kept(1)[1] and "繼續下去" not in kept(1)[1] and not kept(6)[0] and not kept(None)[0] and not kept(1, "tokens")[0] and not kept(1, miss={"gpt": 1})[0]; print("PASS warns first when plenty is left")
# 6 沒有大檔案時完全不受影響
broken[0] = False; d = run("小題目", ("claude", "gpt", "gemini", "grok"), 3, files=[]); assert not d["left"] and max(m.get("round", 0) for m in d["messages"]) == 3; print("PASS small")
# 7 附專案、AI 每次都要求看檔案（最貪心的情況）：看過的程式碼只併入背景一次，之後每次發言只多自己看的那一段
p = os.path.join(T, "proj"); os.makedirs(p)
with open(os.path.join(p, "big.py"), "w", encoding="utf-8") as f: f.write("".join(f"def f{n}(x): return x  # 說明說明說明說明說明說明說明說明\n" for n in range(16000)))
for name, ais in (("專案", ("claude", "gpt")), ("專案四個", ("claude", "gpt", "gemini", "grok"))):
    stage[0] = name; i = engine.start(U, name, p, [{"ai": a} for a in ais], {"clarify": False, "max_rounds": 8}); d = wait(i); u = used(name)
    print(name, {a: v[0] for a, v in u.items()}, {a: sum(s == name and x == a for s, x, *_ in rows) for a in ais}, "共用程式碼", len(engine.Session.from_data(U, d, storage.load_config()).read_context()))
    assert not d["left"] and len(d["reads"]) >= 2 and all(m["reads"] for m in d["messages"] if m["kind"] == "debate" and m["agent"] == "claude"), (d["left"], d.get("reads"))
    assert u["claude"][0] < 620_000 and u["gpt"][0] < 620_000, u
print("PASS project reading budget")
print("ALL OK")
