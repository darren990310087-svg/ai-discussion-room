import os, sys, tempfile
os.environ["APPDATA"] = tempfile.mkdtemp(); sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import providers as p
b = lambda *w: {"groups": [{"buckets": [{"id": "gemini-" + x, "window": x, "name": ""} for x in w]}]}
assert p.agy_plan(b("weekly"))[0] == "免費版或 Plus"
for f in ("5h", "5-hour", "five_hour", "5 hours"): assert p.agy_plan(b(f, "weekly"))[0] == "付費版", f
for x in (None, {}, {"groups": []}, {"groups": [{"buckets": None}]}, b("monthly"), {"groups": None}): assert p.agy_plan(x) == ("", ""), x
# 模型和額度的讀取：用固定的假資料（問真帳號會因為電腦忙而逾時）
import json, types
out = {("models",): "Models:\ngemini-x\tGemini X\n", ("usage", "--json"): json.dumps({"response": "Gemini\tWeekly remaining\t31%\t2026-12-24T00:00:00Z", "command": {"data": b("weekly")}})}
p.find_cli = lambda *a: "agy"; p._run = lambda a, *x: types.SimpleNamespace(stdout=out[tuple(a[1:])])
m, q = p._info_agy({}); assert [x["id"] for x in m] == ["gemini-x"] and q["plan"] == "免費版或 Plus" and [(l["label"], l["left"]) for l in q["limits"]] == [("每週", 31)] and q["limits"][0]["reset"], (m, q)
# 六個 AI 的方案寫法一樣，額度時段也是
for raw, want in (("free", "免費版"), ("Free", "免費版"), ("pro", "付費版 Pro"), ("SuperGrok", "付費版 SuperGrok"), ("付費版", "付費版"), ("免費版或 Plus", "免費版或 Plus"), ("unknown", "方案不明"), (None, "方案不明"), ("", "方案不明")): assert p._plan_name(raw) == want, raw
assert [p._window(x) for x in (300, 10080, 43200)] == ["5 小時內", "每週", "每月"]
print("PASS")
