"""RSI：只留通過審查和測試的改進，真正的程式碼要按「套用」才會動。用假的 AI 和小型假專案，測試腳本真的會跑。"""
import os, sys, tempfile, time
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"])
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import storage, providers as p, engine as e, devmode, rsi
assert storage.APP_DIR.startswith(T)
ROOT = os.path.join(T, "proj"); SRC = os.path.join(ROOT, "app"); os.makedirs(SRC); os.makedirs(os.path.join(ROOT, "tests"))
def put(rel, text, enc="utf-8"):
    with open(os.path.join(ROOT, rel), "w", encoding=enc, newline="") as f: f.write(text)
read = lambda rel: open(os.path.join(ROOT, rel), encoding="utf-8").read()
for n in ("app/main.py", "app/devmode.py", "app/rsi.py"): put(n, "x = 1\n")
put("app/a.py", "v = 0\n"); put("build.ps1", "")
put("tests/x_test.py", f'P = r"{SRC}"; Q = r"{SRC}\\a.py"\n')
# 沒過的條件：a.py 裡有 BAD。測試檔裡的位置沒有改指到副本也算沒過
RUN = '$a = Join-Path (Split-Path $PSScriptRoot) "app\\a.py"; if ((Get-Content $a -Raw) -match "BAD") { "壞在這裡"; exit 1 }; if ((Get-Content "$PSScriptRoot\\x_test.py" -Raw) -notmatch [regex]::Escape($a)) { "位置不對"; exit 1 }; exit 0'
put("tests/run.ps1", RUN, "utf-8-sig")
devmode.project_root = lambda: ROOT; p.configured = lambda *a, **k: True; p.quota_left = lambda *a, **k: 90
LIST = "```json\n" + '{"items": [{"state": "已修好", "text": "項目乙"}, {"state": "還沒修", "text": "項目丙"}, {"state": "亂寫", "text": "不算"}, "x", {"state": "還沒修", "text": "項目丁"}, {"state": "還沒修", "text": "項目戊"}, {"state": "不成立", "text": "項目己", "risk": "亂寫"}, {"state": "還沒修", "text": "項目甲（a.py:1）", "risk": 1}]}' + "\n```"
YES = '```json\n{"worth": true, "kind": "錯誤", "before": "會當掉", "after": "不會當掉", "why": "常碰到"}\n```'; NO = '```json\n{"worth": false, "kind": "", "before": "", "after": "", "why": "只是換寫法"}\n```'; WJ = [YES]
U = {"sub": "local", "email": "", "name": "t", "picture": ""}; log, plan, hook = [], [], [None]; used = []
def fake(ai, system, prompt, cfg, **k):
    ph = "worth" if "你負責把關" in system else "list" if "轉成 JSON" in system else "final" if "會議書記" in system else "write" if "實際修改" in system else "review" if "程式碼審查" in system else "debate"
    log.append((ph, system + prompt)); used.append((ph, ai, cfg["gpt_cli_model"], cfg["gpt_effort"]))
    if hook[0]: hook[0](ph)
    b = {"worth": lambda: WJ[0], "list": lambda: LIST, "final": lambda: "改進a\n需要寫程式：" + ("否" if not plan or "項目丙" in prompt.split("這一輪只處理")[-1][:60] else "是"), "review": lambda: '```json\n{"approve":%s,"issues":["不行"]}\n```' % ("false" if "NOPE" in prompt.replace("-NOPE", "") else "true"),
         "write": lambda: "<<<FILE %s>>>\n%s\n<<<END>>>\n好" % plan.pop(0)}.get(ph, lambda: '論點\n```json\n{"stance":"disagree","proposal":"%s"}\n```' % os.urandom(12).hex())()
    return {"text": b, "in": 1, "out": 1, "cost": 0}
p.call = fake; AIS = [{"ai": "gpt"}, {"ai": "gemini"}]
def go(rounds, steps, focus=""):
    log.clear(); plan[:] = steps; rsi.start(U, AIS, rounds, focus, {"quota_mode": "percent"}); t = time.time() + 90
    while rsi.status()["on"] and time.time() < t: time.sleep(.05)
    s = rsi.status(); assert not s["on"], s; return s
def refuse(fn, word):
    try: fn()
    except ValueError as x: assert word in str(x), x
    else: raise AssertionError("沒有擋下來：" + word)
refuse(lambda: rsi.start(U, AIS, 1, "", {}), "開發者模式"); refuse(rsi.apply, "開發者模式"); devmode.STATE["on"] = True

# 0 真正的專案複製過去之後，要對照 app 以外檔案的測試也要能過（漏複製的話，RSI 一開始就會被擋下來）
import subprocess, types
keep = rsi.APP, rsi.GOOD, rsi.WORK; rsi.APP, rsi.GOOD, rsi.WORK = (os.path.join(T, "full", x) for x in (r"work\app", "good", "work"))   # 放在別的位置，才能跟下面同時跑；最後再看結果
rsi._prepare(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), False); out = open(os.path.join(T, "full.txt"), "w+b"); copy = subprocess.Popen([sys.executable, os.path.join(rsi.WORK, "tests", "phone_test.py")], stdout=out, stderr=out, env={**os.environ, "APPDATA": tempfile.mkdtemp(dir=T)}); rsi.APP, rsi.GOOD, rsi.WORK = keep
rsi.time = types.SimpleNamespace(sleep=lambda s: time.sleep(.03))   # 平常每 0.3 秒看一次討論結束了沒，這裡要等一百多次

# 1 第一輪通過；第二輪測試沒過、修一次還是沒過 → 作廢；第三輪從第一輪的版本接著改，之後找不到了
s = go(5, [("a.py", "v = 1"), ("a.py", "BAD = 1"), ("a.py", "BAD = 2"), ("b.py", "w = 3")], "要快")
assert [x["ok"] for x in s["log"]] == [True, False, True] and "找不到值得改" in s["end"] and s["files"] == ["a.py", "b.py"], s
assert "測試" in s["log"][1]["why"] and any("壞在這裡" in x[1] for x in log if x[0] == "write")   # 測試的輸出有交給 AI 修
tops = [x[1] for x in log if x[0] == "debate"]; assert "要快" in tops[0] and "危險度最高的先改" in tops[0] and rsi.RISK in tops[0] and "已改好：改進a" in tops[-1] and "作廢（沒有通過自動測試）" in tops[-1]
assert read("app/a.py") == "v = 0\n" and not os.path.exists(os.path.join(SRC, "b.py")); print("PASS only tested rounds kept, real code untouched")
# 2 套用：先備份再寫入；不能套用兩次
bk = rsi.apply(); assert read("app/a.py") == "v = 1\n" and read("app/b.py") == "w = 3\n" and os.path.isfile(bk) and not rsi.status()["files"]; refuse(rsi.apply, "沒有可以套用"); print("PASS apply")
# 3 審查沒過、改到不能改的檔案 → 作廢
cfg = storage.load_config(); cfg["review_rounds"] = 1; storage.save_config(cfg)
s = go(2, [("a.py", "NOPE = 1"), ("rsi.py", "y = 2")]); assert [x["ok"] for x in s["log"]] == [False, False] and not s["files"] and "審查" in s["log"][0]["why"] and "不能改" in s["log"][1]["why"], s; print("PASS rejected and protected")
# 4 開始之後真正的程式碼又被改過 → 不套用
s = go(1, [("a.py", "v = 9")]); assert s["files"] == ["a.py"]; put("app/main.py", "x = 2\n"); refuse(rsi.apply, "又被改過"); assert read("app/a.py") == "v = 1\n"; print("PASS no apply over newer code")
# 5 中途按停止：這一輪作廢，之前通過的還在
def h(ph):
    if ph == "write" and len(plan) == 1: rsi.stop()
hook[0] = h; s = go(3, [("a.py", "v = 5"), ("a.py", "v = 6")]); hook[0] = None
assert "按了停止" in s["end"] and s["files"] == ["a.py"] and [x["ok"] for x in s["log"]] == [True, False], s; rsi.apply(); assert read("app/a.py") == "v = 5\n"; print("PASS stop keeps finished rounds")
# 6 現在的版本本來就沒過測試 → 不花 AI 額度
put("app/a.py", "BAD\n"); s = go(1, [("a.py", "v = 7")]); assert "本來就沒有通過" in s["end"] and not log; put("app/a.py", "v = 5\n"); print("PASS baseline first")
# 7 跑到一半 App 關掉：重開後不會卡在「進行中」
rsi.S["on"] = True; rsi._save(); rsi.S.clear(); s = rsi.status(); assert not s["on"] and "關掉" in s["end"]; print("PASS restart")
def quick():   # 跟 RUN 一樣的條件，但不開 PowerShell（每次約 0.5 秒）。真的那條路在第 1～6、10b 段測
    bad = devmode.self_test(rsi.APP) or ["壞在這裡"] * ("BAD" in open(os.path.join(rsi.APP, "a.py"), encoding="utf-8").read()); return not bad, "\n".join(bad)
ps_test, rsi._test = rsi._test, quick

# 8 用自己的一場討論：先清點，再一輪修一項還沒修的；最後看得出什麼修完、什麼沒有
storage.save_debate("local", {"id": "mine", "topic": "我的討論", "status": "limit", "created": 1, "final": {"text": "結論甲乙丙"}, "messages": []})
storage.save_debate("local", {"id": "nofinal", "topic": "x", "status": "error", "created": 1, "final": None, "messages": []})
refuse(lambda: rsi.start(U, AIS, 1, "", {"source": "nofinal"}), "還沒有結論"); refuse(lambda: rsi.start(U, AIS, 1, "", {"source": "../x"}), "還沒有結論"); assert not rsi.status()["on"]
real_start = rsi.start; rsi.start = lambda u, a, n, f, o: real_start(u, a, n, f, {**o, "source": "mine"}); st = lambda s: [(x["text"][:3], x["state"]) for x in s["items"]]
s = go(0, [("a.py", "v = 9")]); assert "清點完了" in s["end"] and st(s) == [("項目甲", "open"), ("項目乙", "fixed"), ("項目丙", "open"), ("項目丁", "open"), ("項目戊", "open"), ("項目己", "invalid")] and not s["log"] and len(plan) == 1, s
assert any("結論甲乙丙" in x[1] for x in log) and not any(x[0] == "write" for x in log); print("PASS check only")
def slow(bad):
    def h(ph):
        if ph == "list" and sum(x[0] == "list" for x in log) <= bad: raise p.SlowError("回應逾時")
    return h
hook[0] = slow(1); s = go(0, []); assert "清點完了" in s["end"] and len(s["items"]) == 6 and sum(x[0] == "list" for x in log) == 2, s   # 一個 AI 逾時：換下一個整理，清點不會白做
hook[0] = slow(9); s = go(0, []); hook[0] = None; assert "回應逾時" in s["end"] and sum(x[0] == "list" for x in log) == 2, s; print("PASS slow list maker replaced")
s = go(3, [("a.py", "v = 11"), ("a.py", "BAD = 1"), ("a.py", "BAD = 2")])   # 甲修好、丙看過不用改、丁沒過測試、戊沒輪到
assert st(s) == [("項目甲", "fixed"), ("項目乙", "fixed"), ("項目丙", "invalid"), ("項目丁", "failed"), ("項目戊", "open"), ("項目己", "invalid")] and s["files"] == ["a.py"] and s["source"]["topic"] == "我的討論" and "3 輪都跑完了" in s["end"], s
assert [bool(x.get("skip")) for x in s["log"]] == [False, True, False] and s["items"][0]["n"] == 1 and "測試" in s["items"][3]["note"]
s = go(9, [("a.py", "v = 21"), ("a.py", "v = 22"), ("a.py", "v = 23")]); assert "都處理過了" in s["end"] and [x[1] for x in st(s)] == ["fixed", "fixed", "invalid", "fixed", "fixed", "invalid"], s; print("PASS from my discussion, item by item")

# 9 RSI 自己的額度：寫程式上限照每個 AI 分開設的；測試沒過再修一次，不會多給一份額度
rsi.start = lambda u, a, n, f, o: real_start(u, [{"ai": "gpt", "cap_pct": 4}, {"ai": "gemini", "cap_pct": 6}], n, f, {**o, "code_caps": {"gpt": {"pct": 7}, "gemini": {"pct": 12}}})
s = go(1, [("a.py", "BAD = 1"), ("a.py", "v = 31")]); d = storage.load_debate("local", s["log"][0]["sid"]); assert s["log"][0]["ok"], s
assert [d["quota"]["caps"][a]["pct"] for a in ("gpt", "gemini")] == [4, 6] and [d["code"]["caps"][a]["pct"] for a in ("gpt", "gemini")] == [7, 12]
assert sum(m["kind"] == "code" for m in d["messages"]) == 2 and not d["code"]["seg_by"], d["code"]
assert storage.clean_prefs({"rsi": {"claude": {"pct": 3, "code": 500}, "gpt": {"pct": "x"}, "no": {"pct": 1}, "grok": 5}})["rsi"] == {"claude": {"pct": 3, "code": 100}, "gpt": {}}
assert storage.clean_prefs({"sel": {"gpt": {"on": True, "code": 22, "codeTok": 5e9}, "grok": {"code": "x"}}})["sel"] == {"gpt": {"on": True, "role": "", "custom": "", "code": 22, "codeTok": 1000000}, "grok": {"on": False, "role": "", "custom": ""}}; print("PASS separate quota per AI")

# 10 通過、還沒套用的改進會留著：只清點、再跑一次都從那個版本接著做；要按捨棄才丟掉
rsi.start = lambda u, a, n, f, o: real_start(u, a, n, f, {**o, "source": "mine"}); assert rsi.status()["files"] == ["a.py"]; good = lambda: open(os.path.join(rsi.GOOD, "a.py"), encoding="utf-8").read()
assert good() == "v = 31\n"; s = go(0, []); assert s["files"] == ["a.py"] and good() == "v = 31\n"
s = go(1, [("b.py", "w = 4")]); assert s["files"] == ["a.py", "b.py"] and good() == "v = 31\n", s; rsi.discard(); assert not rsi.status()["files"]; refuse(rsi.apply, "沒有可以套用")
s = go(1, [("a.py", "v = 41")]); assert s["files"] == ["a.py"]; put("app/main.py", "x = 3\n"); s = go(0, []); assert not s["files"] and good() == "v = 5\n"; print("PASS untaken improvements kept"); rsi.discard()   # 真正的程式碼又被改過：舊的改進已經不能套用，從新的開始
# 10b 只挑幾項安裝：接在沒選的項目後面改的要一起選；組合要先通過測試；沒通過就什麼都不動
rsi._test = ps_test; mine = rsi.start; rsi.start = real_start; A = "".join(f"l{i} = 0\n" for i in range(9)); put("app/a.py", A); ed = lambda t, i, v: t.replace(f"l{i} = 0", f"l{i} = {v}")
s = go(3, [("a.py", ed(A, 1, 1)), ("a.py", ed(ed(A, 1, 1), 7, 2)), ("a.py", ed(ed(ed(A, 1, 1), 7, 2), 2, 3))]); now = lambda: read("app/a.py").rstrip("\n") + "\n"
assert [(x["id"], x["files"]) for x in s["steps"]] == [(1, ["a.py"]), (2, ["a.py"]), (3, ["a.py"])], s
refuse(lambda: rsi.apply([]), "至少選一項"); refuse(lambda: rsi.apply([2, 3]), "第 3 項"); assert read("app/a.py") == A and len(rsi.status()["steps"]) == 3 and not rsi.status()["on"]
put("tests/run.ps1", RUN.replace("BAD", "l7 = 2"), "utf-8-sig"); refuse(lambda: rsi.apply([2]), "沒有通過自動測試"); put("tests/run.ps1", RUN, "utf-8-sig"); assert read("app/a.py") == A and rsi.status()["files"]
rsi.apply([2]); assert now() == ed(A, 7, 2) and not rsi.status()["steps"] and "1 項" in rsi.status()["end"], read("app/a.py")
s = go(2, [("b.py", "w = 8"), ("c.py", "z = 1")]); real_put = rsi._put_bytes
def full(p, b):
    if p.endswith("c.py") and "app" in p and b and b"z = 1" in b: raise PermissionError("鎖住")
    real_put(p, b)
before_b = read("app/b.py"); rsi._put_bytes = full; refuse(rsi.apply, "已換回原本的程式碼"); rsi._put_bytes = real_put; assert read("app/b.py") == before_b and rsi.status()["files"] and rsi.status()["steps"]   # 裝到一半失敗：全部換回去
rsi.apply([1, 2]); assert read("app/b.py").strip() == "w = 8" and read("app/c.py").strip() == "z = 1"
s = go(1, [("a.py", "v = 77")]); rsi.S.clear(); assert rsi.status()["files"]; put("app/main.py", "x = 9\n"); rsi.S.clear(); s = rsi.status(); assert not s["files"] and "過期" in s["end"]
m = lambda *t: rsi._merge(*(x if x is None else x.encode() for x in t)); assert m("1\n2\n3\n4\n", "1\n4\n", "0\n1\n2\n3\n4\n") == (True, b"0\n1\n4\n") and m(None, "x", None) == (True, b"x") and m("x", None, "x") == (True, None) and not m("x", None, "y")[0] and not m("1\n", "2\n", "3\n")[0]
put("app/a.py", "v = 5\n"); rsi.start = mine; rsi._test = quick; print("PASS pick which improvements to install")
# 11 按停止、額度到了：那一項還是「還沒修」，不是「沒修好」
def h(ph):
    if ph == "write": rsi.stop()
hook[0] = h; s = go(3, [("a.py", "v = 51")]); hook[0] = None; assert s["items"][0]["state"] == "open" and "停下" in s["items"][0]["note"] and s["log"][0]["halt"] and rsi.S["past"][-1].startswith("做到一半："), s
left = {"gpt": 90, "gemini": 90}; p.quota_left = lambda a, *x, **k: left.get(a)
def h(ph):
    if ph == "write": left["gpt"] = 50
hook[0] = h; s = go(3, [("a.py", "v = 52")]); hook[0] = None; assert s["items"][0]["state"] == "open" and "上限" in s["end"] and s["log"][0]["halt"], s
assert storage.clean_prefs({"rsi": {"grok": {"on": False, "pct": 5}, "gpt": {"on": "yes"}}})["rsi"] == {"grok": {"on": False, "pct": 5}, "gpt": {}}; print("PASS interrupted is not failed")

# 12 整次最多是真的上限：（這裡一次呼叫算 2%，8% 時還能開始，所以最多到 12%）每一段都算進去；用完的 AI 不再參加，剩不到 2 個就停
left.update(gpt=90, gemini=90, claude=90); cost = {"gpt": 2, "gemini": 1, "claude": 0}; real_call = p.call
def spend(ai, *a, **k): left[ai] -= cost[ai]; return real_call(ai, *a, **k)
p.call = spend; three = [{"ai": a, "cap_pct": 20} for a in ("gpt", "gemini", "claude")]
rsi.start = lambda u, a, n, f, o: real_start(u, three if tot.get("claude") else three[:2], n, f, {**o, "totals": tot, "code_caps": {x: {"pct": 20} for x in cost}})
tot = {"gpt": 9, "gemini": 50}; s = go(5, [("b.py", "v = %d" % k) for k in range(9)])
assert "整次的額度上限用完了（ChatGPT 用了 " in s["end"] and "，上限 9%" in s["end"] and "分配給" not in str(s) and len(s["log"]) == 1 and 9 <= s["used"]["gpt"] <= 12 and s["totals"] == {"gpt": 9, "gemini": 50}, (s["end"], s["used"], len(s["log"]))
p.call = lambda ai, *a, **k: spend(ai, *a, **k); three = [{"ai": a, "cap_pct": 20} for a in ("gpt", "gemini", "grok")]; left["grok"] = 90; cost["grok"] = 0
tot = {"gpt": 4, "gemini": 50, "grok": 50, "claude": 1}; s = go(2, [("b.py", "v = %d" % (k + 20)) for k in range(9)]); a, b = [storage.load_debate("local", x["sid"]) for x in s["log"]]
assert [x["ok"] for x in s["log"]] == [True, True] and [x["ai"] for x in b["participants"]] == ["gemini", "grok"] and s["used"]["gpt"] == 4, (s["end"], s["used"], s["log"])   # 剛好用完就不再用
assert list(a["left"]) == ["gpt"] and not any(m["agent"] == "gpt" and m["kind"] in ("review", "code") for m in a["messages"]), a["left"]; p.call = real_call; print("PASS whole-run cap is real")

# 13 三個 AI、審查的一個到上限：只讓它退出，其他人把這一輪做完；它的意見照樣要修
left.update(gpt=90, gemini=90, grok=90); cost = {"gpt": 0, "gemini": 5, "grok": 0}; p.call = lambda ai, *a, **k: spend(ai, *a, **k); three = [{"ai": a, "cap_pct": 50} for a in ("gpt", "gemini", "grok")]
rsi.start = lambda u, a, n, f, o: real_start(u, three, n, f, {**o, "code_caps": {"gpt": {"pct": 20}, "gemini": {"pct": 4}, "grok": {"pct": 20}}}); cfg = storage.load_config(); cfg["review_rounds"] = 2; storage.save_config(cfg)
s = go(1, [("b.py", "NOPE = 5"), ("b.py", "v = 88")]); a = storage.load_debate("local", s["log"][0]["sid"]); assert s["log"][0]["ok"] and list(a["left"]) == ["gemini"] and sorted(m["agent"] for m in a["messages"] if m["kind"] == "review") == ["gemini", "grok", "grok"], (s, [(m["agent"], m["kind"]) for m in a["messages"]])
assert any("不再參加這次的寫程式" in m["body"] for m in a["messages"]); p.call = real_call; print("PASS exhausted reviewer leaves, round goes on")
# 14 做到一半的、作廢的，連同審查意見記下來，下次接著做
rsi.start = real_start; cfg["review_rounds"] = 1; storage.save_config(cfg); s = go(1, [("a.py", "NOPE = 2")]); assert "審查意見：不行" in rsi.S["past"][-1]; go(1, []); assert any("審查意見：不行" in x[1] for x in log if x[0] == "debate"); print("PASS review notes carried over")

# 記住的舊紀錄有總長度上限，留最近的
rsi.S["past"] = [f"第{n}筆" + "意" * 1400 for n in range(20)]; t = rsi._topic(1); assert len(t) < 5500 and "第19筆" in t and "第18筆" in t and "第5筆" not in t; print("PASS past is capped")

# 15 沒有意義的不動手寫；連續兩輪就提早停；精修要說得出差別
rsi.start = real_start; p.quota_left = lambda *a, **k: 90; rsi.discard(); rsi.S["past"] = []; WJ[0] = NO; s = go(5, [("a.py", "v = 91")]); assert len(s["log"]) == 2 and all(x["dull"] for x in s["log"]) and "提早停下" in s["end"] and not any(x[0] == "write" for x in log) and sum(x[0] == "worth" for x in log) == 2 and "只是換寫法" in rsi.S["past"][-1], s
assert "說沒有完全沒關係" in [x[1] for x in log if x[0] == "debate"][0]
for bad in ('{"worth": true, "before": "", "after": "", "why": ""}', '{"worth": true, "before": "一樣", "after": "一樣", "why": ""}'): WJ[0] = "```json\n" + bad + "\n```"; s = go(1, [("a.py", "v = 92")]); assert s["log"][0]["dull"] and "說不出" in s["log"][0]["why"], s
WJ[0] = "看不懂格式"; s = go(1, [("a.py", "v = 93")]); assert s["log"][0]["ok"] and s["log"][0]["gain"] == ""   # 問不出結果：放行，後面還有別的關卡
WJ[0] = YES; s = go(1, [("a.py", "v = 94")]); assert s["log"][0]["ok"] and s["log"][0]["gain"] == "錯誤：會當掉 → 不會當掉"; WJ[0] = NO.replace("```json\n", "").replace("\n```", ""); assert "```" not in WJ[0]; s = go(1, [("a.py", "v = 95")]); assert s["log"][0]["dull"]; WJ[0] = YES   # 真的 ChatGPT 會直接給 JSON、不加外框
assert len(e.split_json('{"items": [{"state": "還沒修", "text": "x"}]}')[1]["items"]) == 1; print("PASS meaningless work skipped before writing")
# 16 寫完發現只改註解、排版，或改回之前的版本：作廢，不跑測試
s = go(1, [("a.py", "# 新註解\nv  =  94   # 說明")]); assert "註解或排版" in s["log"][0]["why"], s; s = go(1, [("a.py", "v = 93")]); assert "改回了之前" in s["log"][0]["why"], s
def two(name, old, new):
    for d, t in ((rsi.GOOD, old), (rsi.APP, new)): open(os.path.join(d, name), "w", encoding="utf-8").write(t)
    return rsi._same(name)
assert two("t.py", 'def f():\n    """舊說明"""\n    return 1\n', "def f():\n    return 1  # x\n") and not two("t.py", "x = 1\n", "x = 2\n") and not two("t.py", "x = 1\n", "x = (\n") and two("t.js", "a( 1 );\n", "// 說明\na(1);\n") and not two("t.css", ".a .b{}\n", ".a.b{}\n") and not two("t.js", 'u = "https://a"\n', 'u = "https://b"\n'); print("PASS cosmetic changes and flip-flops rejected")
# 17 RSI 自己的模型和思考強度：討論、判斷、寫程式、審查都照用，不會改到主畫面的設定；亂寫的模型名稱要擋下來
import main
dev = main.rsi_models([{"ai": "gpt", "model": "gpt-rsi", "effort": "low"}, {"ai": "gemini"}, {"ai": "x", "model": "y"}, 5]); assert dev == {"gpt_cli_model": "gpt-rsi", "gpt_effort": "low"}, dev
refuse(lambda: main.rsi_models([{"ai": "gpt", "model": "--bad"}]), "格式不正確"); assert main.rsi_models(None) == {}
before = storage.load_config(); used.clear(); plan[:] = [("a.py", "v = 95")]; rsi.start(U, AIS, 1, "", {"quota_mode": "percent", "device": dev}); t = time.time() + 60
while rsi.status()["on"] and time.time() < t: time.sleep(.05)
assert {"debate", "worth", "write", "review"} <= {x[0] for x in used} and all(x[2:] == ("gpt-rsi", "low") for x in used), used
assert storage.load_config() == before; print("PASS rsi uses its own model and effort")
# 18 跑到一半加額度：那一場和整次上限一起加，本來會停的就接著跑；沒在跑、沒參加的不能加
refuse(lambda: rsi.add(U, "gpt", 5), "沒有在跑"); rsi.discard(); WJ[0] = YES; hits = []
def h(ph):
    if ph == "write" and not hits:
        hits.append(1); refuse(lambda: rsi.add(U, "claude", 5), "沒有參加"); refuse(lambda: rsi.add(U, "gpt", 0), "沒有填")
        c = e._running[rsi.S["sid"]].data["code"]["caps"]["gpt"]; was = c["pct"]; rsi.add(U, "gpt", 40); assert c["pct"] >= was + 40, c
        high, now = rsi.S["totals"]["gpt"], c["pct"]; rsi.add(U, "gpt", -5); assert rsi.S["totals"]["gpt"] == high - 5 and c["pct"] == now - 5, (high, rsi.S["totals"], c)
left.update(gpt=90, gemini=90); cost = {"gpt": 2, "gemini": 1}; p.quota_left = lambda ai, *a, **k: left[ai]; p.call = lambda ai, *a, **k: spend(ai, *a, **k); hook[0] = h
plan[:] = [("b.py", "v = %d" % (k + 40)) for k in range(9)]; rsi.start(U, [{"ai": a, "cap_pct": 20} for a in ("gpt", "gemini")], 2, "", {"quota_mode": "percent", "totals": {"gpt": 9, "gemini": 50}, "code_caps": {x: {"pct": 20} for x in cost}}); t = time.time() + 60
while rsi.status()["on"] and time.time() < t: time.sleep(.05)
hook[0] = None; p.call = real_call; s = rsi.status(); assert hits and s["totals"] == {"gpt": 44, "gemini": 50} and len(s["log"]) == 2 and "都跑完了" in s["end"], (s["end"], s["used"], s["totals"], s["log"]); print("PASS top up during rsi")
# 19 RSI 暫停：寫程式途中暫停，審查不會開始；繼續後照樣跑完。暫停中按停止也停得下來
refuse(lambda: rsi.pause(True), "沒有在跑"); p.quota_left = lambda *a, **k: 90; rsi.discard()
for end in ("go", "stop"):
    log.clear(); plan[:] = [("a.py", "v = 9%d" % (6 + (end == "go")))]; hook[0] = lambda ph: ph == "write" and rsi.pause(True); rsi.start(U, AIS, 1, "", {"quota_mode": "percent"}); t = time.time() + 60
    while not any(x[0] == "write" for x in log) and time.time() < t: time.sleep(.05)
    time.sleep(1.5); s = rsi.status(); assert s["on"] and s["paused"] and not any(x[0] == "review" for x in log), (s, [x[0] for x in log])
    hook[0] = None; rsi.pause(False) if end == "go" else rsi.stop()
    while rsi.status()["on"] and time.time() < t: time.sleep(.05)
    s = rsi.status(); assert not s["on"] and not s["paused"] and (s["log"][0]["ok"] if end == "go" else "停止" in s["end"]), s
print("PASS rsi pause")
# 20 跳過寫程式：不跑測試、不改程式，只留下討論；同一次不重複提，之後會寫程式的那次可以接著做
rsi.discard(); rsi.S["past"] = []; log.clear(); plan[:] = [("a.py", "v = 98")] * 5; real_test, rsi._test = rsi._test, lambda: 1 / 0
rsi.start(U, AIS, 2, "", {"quota_mode": "percent", "talk": True}); t = time.time() + 60
while rsi.status()["on"] and time.time() < t: time.sleep(.05)
s = rsi.status(); rsi._test = real_test; tops = [x[1] for x in log if x[0] == "debate"]
assert "都跑完了" in s["end"] and [x.get("talk") for x in s["log"]] == [True, True] and not s["files"] and not any(x[0] in ("write", "review") for x in log), s
assert "只討論過：改進a" in tops[-1] and "這次不要重複提" in tops[-1]; s = go(1, [("a.py", "v = 99")]); assert s["log"][0]["ok"] and s["files"] == ["a.py"] and "可以直接接著做" in [x[1] for x in log if x[0] == "debate"][0], s; print("PASS talk only")
copy.wait(180); out.seek(0); assert copy.returncode == 0, out.read().decode("utf-8", "replace")[-1500:]; print("PASS real project copy is complete")
