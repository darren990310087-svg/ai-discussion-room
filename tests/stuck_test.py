# 討論卡住（一直爭同一點）→ 停下來問使用者；回答後照決定接著討論，不會一直問
import guard.sitecustomize  # noqa  單獨執行時也不碰真正的紀錄
import sys, os, time, json
sys.path.insert(0, r"C:\claude\AI討論\app")
import engine as e, providers as p, storage
p.configured = lambda *a: True; p.quota_left = lambda *a, **k: None
U = {"sub": "stucktest", "email": "", "name": "T", "picture": ""}; calls = []; n = [0]
WORDS = ["先做登入再做付款", "Use a queue for retries", "版面改成三欄比較好", "delete the cache every night", "把價格寫在第一頁", "ship weekly, not monthly"]
def J(stance):
    n[0] += 1; return "```json\n" + json.dumps({"stance": stance, "proposal": f"{WORDS[n[0] % 6]} {n[0]}", "claims": [{"text": "x", "source": "常識"}]}, ensure_ascii=False) + "\n```"
Q = lambda i=1: '```json\n{"questions":[{"q":"要快還是要便宜%d？","options":["快：貴一點","便宜：慢一點"]}]}\n```' % i
def use(judge, say=lambda pr: "disagree"):
    calls.clear()
    def fake(ai, system, prompt, cfg, **k):
        kind = "judge" if "是不是卡住了" in prompt else "sum" if "會議書記" in system else "again" if "判斷清楚" in system or "關鍵項目" in system else "talk"; calls.append((kind, ai, system, prompt))
        if kind == "judge": return {"text": judge(sum(c[0] == "judge" for c in calls)), "in": 1, "out": 1, "cost": 0}
        return {"text": "【答案】結論" if kind == "sum" else J(say(prompt)), "in": 1, "out": 1, "cost": 0}
    p.call = fake
def wait(i):
    while i in e._running or i in e._settling: time.sleep(.02)
    d = storage.load_debate("stucktest", i); assert not d["error"], d["error"]; return d
def go(rounds=6, **o): return wait(e.start(U, "怎麼做比較好", "", [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": False, "max_rounds": rounds, **o}))
top = lambda d: max(m["round"] for m in d["messages"] if m["kind"] == "debate"); judged = lambda: sum(c[0] == "judge" for c in calls)
bg = lambda: {c[1]: c[2].split(p.TASK_MARK)[0] for c in calls if c[0] == "talk"}

use(lambda k: Q(k), lambda pr: "agree" if "使用者的決定" in pr else "disagree"); d = go()
assert (d["stage"], d["status"], top(d), judged(), len(d["questions"])) == ("awaiting_user", "waiting", 3, 1, 1), d["stage"]; old = bg()
e.answer(U, d["id"], ["快：貴一點"]); d = wait(d["id"])
assert d["status"] == "consensus" and top(d) == 4 and any("快：貴一點" in c[3] for c in calls if c[0] == "talk") and "快：貴一點" in calls[-1][3]
assert bg() == old; print("PASS asks when stuck, follows the decision, shared background unchanged")
use(lambda k: Q(k), lambda pr: "agree" if "使用者的決定" in pr else "disagree"); d = go(); assert d["stage"] == "awaiting_user"; calls.clear()   # 第一個 AI 同意時，另一個還沒看到使用者的決定
e.answer(U, d["id"], ["便宜：慢一點"]); d = wait(d["id"]); assert d["status"] == "consensus" and {c[1] for c in calls if c[0] == "talk"} == {"claude", "gpt"}, "有 AI 還沒看到使用者的決定就算共識"; print("PASS everyone sees the decision before agreeing")

use(lambda k: '{"questions":[]}'); d = go(); assert d["status"] == "limit" and top(d) == 6 and judged() == 3 and not d["questions"]   # 第 3、5、最後一輪
use(lambda k: 1 / 0); assert go()["status"] == "limit"; use(lambda k: Q()); d = go(ask=False); assert d["status"] == "limit" and not judged(); d = go(2); assert not judged(); print("PASS not stuck / judge failed / RSI / short talk: goes on as before")

use(lambda k: Q(k)); d = go(3); assert d["stage"] == "awaiting_user"; e.answer(U, d["id"], ["便宜"]); d = wait(d["id"])
assert d["stage"] == "awaiting_user" and top(d) == 5 and d["max_rounds"] == 5 and len(d["questions"]) == 2 and d["answers"] == ["便宜", ""]   # 最後一輪才問：多給兩輪
e.answer(U, d["id"], ["都可以"]); d = wait(d["id"]); assert d["status"] == "limit" and judged() == 2 and top(d) == 7; print("PASS two more rounds, asks twice at most")
use(lambda k: Q(k)); d = go(); e.answer(U, d["id"], None, True); d = wait(d["id"]); assert d["status"] == "limit" and top(d) == 6 and judged() == 1; print("PASS skipped: never asks again")
use(lambda k: Q(1)); d = go(); e.answer(U, d["id"], ["快"]); d = wait(d["id"]); assert d["status"] == "limit" and len(d["questions"]) == 1; print("PASS same question is not repeated")
def halt(k):   # 正在判斷有沒有卡住時按停止：算「已停止」，不能寫成僵局，也不再問
    e.stop(next(iter(e._running))); return Q(k)
use(halt); WORDS[:] = ["同一句話"] * 6; d = go(); assert d["status"] == "stopped" and not d["questions"], d["status"]; print("PASS stop while checking")
use(lambda k: Q(k), lambda pr: "agree"); real = p.call
def half(ai, system, prompt, cfg, **k):   # 半個表情符號：照樣存得進去、討論得完
    r = real(ai, system, prompt, cfg, **k); return {**r, "text": "\ud83d " + r["text"].replace('"proposal": "', '"proposal": "\\ud83d')}
p.call = half; d = go(); assert d["stage"] == "done" and any("?" in m["body"] for m in d["messages"]), d["stage"]; print("PASS broken emoji")
