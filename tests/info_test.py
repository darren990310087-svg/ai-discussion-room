from unittest import mock
# 額度更新要快：模型清單和額度同時查、模型清單記一小時；其中一個逾時不影響另一個
import os, sys, json, subprocess, threading, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import providers as p, storage
p.find_cli = lambda a, c: a; p.cli_mode = lambda *a: True; p.logged_in = lambda *a, **k: True
cfg, ran, late, both = storage.load_config(), [], set(), threading.Barrier(2)
OUT = {("claude", "auth"): json.dumps({"subscriptionType": "pro"}), ("claude", "-p"): json.dumps({"result": "Current session: 40% used"}),
       ("claude", "hello"): json.dumps({"type": "system"}) + "\n" + json.dumps({"type": "control_response", "response": {"response": {"models": [
           {"value": "default", "resolvedModel": "claude-opus-5-5", "displayName": "Default"}, {"value": "sonnet", "resolvedModel": "claude-sonnet-5-5", "displayName": "Sonnet 5.5", "supportedEffortLevels": ["low", "high"]},
           {"value": "opus", "resolvedModel": "claude-opus-5-5", "displayName": "Opus 5.5", "supportedEffortLevels": ["low", "max"]}, {"value": "claude-haiku-4-5", "displayName": "Haiku 4.5"}]}}}),
       ("gemini", "models"): "gemini-x\tGemini X\ngemini-4-neon-low\tGemini Neon (Low)\ngemini-4-neon-xhigh\tGemini Neon (XHigh)\nclaude-opus-5-5-high\tClaude Opus 5.5 (High)\n", ("gemini", "usage"): json.dumps({"response": "Gemini\tWeekly remaining\t31%\t2026-12-24T00:00:00Z"}),
       ("grok", "models"): "* grok-4.7\n", ("grok", "usage"): json.dumps({"plan": "Free", "usedPercent": 96, "period": "weekly"})}
def run(a, timeout=0, input=None):
    k = (a[0], "hello" if input else a[1]); ran.append(k)
    if meet and not input: both.wait(30)   # 兩個都到了才往下走：一個接一個查的話會在這裡逾時
    if k in late: raise subprocess.TimeoutExpired(a, timeout)
    return types.SimpleNamespace(stdout=OUT[k], stderr="", returncode=0)
p._run = run
WANT = {"claude": ("付費版 Pro", 60), "gemini": ("方案不明", 31), "grok": ("免費版", 4)}
for a, (plan, left) in WANT.items():
    meet = True; i = p.ai_info(a, cfg, True); q = i["quota"]
    assert q["plan"] == plan and q["limits"][0]["left"] == left and i["models"] and not q["note"], (a, i)
    meet = False; ran.clear(); assert p.ai_info(a, cfg, True)["quota"]["limits"][0]["left"] == left and len(ran) == 1, (a, ran)
print("PASS 同時查、第二次只查額度")
# Claude：清單照官方工具回報的，補上它還沒列的新版；同系列舊的標成舊版；設定裡存的簡稱要對得到版本
m = p.ai_info("claude", {**cfg, "claude_model": "opus"}); names = [x["name"] for x in m["models"]]
assert m["model"] == "claude-opus-5-5" and names == ["Opus 5.6", "Fable 5.2", "Sonnet 5.6", "Haiku 5.5", "Opus 5.5", "Sonnet 5.5", "Haiku 4.5"], (m["model"], names)
assert [x["name"] for x in m["models"] if x["old"]] == names[4:] and next(x for x in m["models"] if x["name"] == "Opus 5.5")["efforts"] == ["low", "max"] and not m["models"][-1]["efforts"]
assert p.ai_info("claude", {**cfg, "claude_model": "claude-opus-5-6"})["model"] == "claude-opus-5-6" and p.ai_info("claude", {**cfg, "claude_model": "x"})["model"] == "x"
# Gemini：名稱補上版本；思考強度拆出來給另一格選。Grok：名稱好讀
g = {x["id"]: x for x in p.ai_info("gemini", cfg)["models"]}
assert (g["gemini-4-neon-low"]["name"], g["gemini-4-neon-low"]["base"], g["gemini-4-neon-low"]["effort"]) == ("Gemini 4 Neon", "gemini-4-neon", "low") and g["gemini-x"] == {"id": "gemini-x", "name": "Gemini X", "desc": ""}, g
assert p.ai_info("grok", cfg)["models"][0]["name"] == "Grok 4.7"
# 每張卡片只能有自己家的模型：官方工具給了別家的也不列；以前選到的改回預設，不會偷偷用別家的 AI 回答
import storage
mine = {"claude": "claude", "gpt": "gpt", "gemini": "gemini", "grok": "grok"}
assert all(k in x["id"] for a, k in mine.items() for x in p.ai_info(a, cfg)["models"]) and not any("claude" in x for x in g)
assert storage.own_model("mistral", "codestral-2") and storage.own_model("mistral", "mistral-medium-latest") and not storage.own_model("mistral", "zai-glm-5-3") and storage.own_model("copilot", "claude-x")
for bad, good in (("claude-opus-5-5-high", ""), ("gemini-helium-low", "gemini-helium-low")):
    with mock.patch.object(storage, "_saved_config", lambda: {"gemini_cli_model": bad, "mistral_cli_model": "zai-glm-5-3", "claude_model": "claude-opus-5-6"}): c2 = storage.load_config()
    assert (c2["gemini_cli_model"], c2["mistral_cli_model"], c2["claude_model"]) == (good, "", "claude-opus-5-6")
print("PASS 只有自己家的模型")
# ChatGPT：這個帳號不能選的版本要列出來並鎖住；官方工具自己用的不列
p._codex_rpc = lambda exe, calls: [{"data": [{"id": "gpt-6-luna", "displayName": "GPT-6-Luna", "isDefault": True, "supportedReasoningEfforts": [{"reasoningEffort": "low"}, {"reasoningEffort": "怪"}]}, {"id": "gpt-5.6-terra", "hidden": True}, {"id": "codex-auto-review", "hidden": True}]}, {}]
assert [(x["id"], x["locked"], x["efforts"]) for x in p.ai_info("gpt", cfg, True)["models"]] == [("gpt-6-luna", False, ["low"]), ("gpt-5.6-terra", True, [])]; print("PASS 模型版本")
late.update({("gemini", "usage"), ("grok", "usage")})
for a in ("gemini", "grok"):
    i = p.ai_info(a, cfg, True); assert i["models"] and "太忙" in i["quota"]["note"] and not i["quota"]["limits"], (a, i)
late.clear(); p._slow_cache.clear(); late.add(("gemini", "models"))
i = p.ai_info("gemini", cfg, True); assert not i["models"] and i["quota"]["limits"][0]["left"] == 31, i
late.clear(); assert p.ai_info("gemini", cfg, True)["models"]; print("PASS 一個逾時不影響另一個")
# Copilot、Mistral 的 %：用假的背景服務（真的開一個程式，兩種訊息格式都走過）
import os, tempfile, textwrap, time
fake = os.path.join(tempfile.mkdtemp(), "srv.py")
open(fake, "w", encoding="utf-8").write(textwrap.dedent("""
    import sys, json
    framed, i, o = sys.argv[1] == "f", sys.stdin.buffer, sys.stdout.buffer
    def put(j):
        b = json.dumps(j).encode(); o.write(b"Content-Length: %d\\r\\n\\r\\n%s" % (len(b), b) if framed else b + b"\\n"); o.flush()
    while True:
        l = i.readline()
        if not l: break
        if framed: n = int(l.split(b":")[1]); i.readline(); l = i.read(n)
        j = json.loads(l); m = j["method"]
        if m == "die": break
        if m == "session/prompt":
            assert j["params"] == {"sessionId": "s1", "prompt": [{"type": "text", "text": "/usage"}]}
            put({"method": "session/update", "params": {"update": {"content": {"type": "text", "text": "Vibe plan: 42% used, resets on 1 Dec 2026."}}}})
        if m == "_account/read" and len(sys.argv) > 2: put({"id": j["id"], "result": {"status": "ready", "plan": {"title": "Free"}, "budget": {"usagePercentage": 1.51600485, "resetAt": "2027-01-22T00:00:00Z"}}}); continue
        if m == "_account/read": put({"id": j["id"], "error": {"code": -32601, "message": "old"}}); continue
        put({"id": j["id"], "result": {"session/new": {"sessionId": "s1", "configOptions": [{"id": "mode", "options": [{"value": "ask"}]}, {"id": "model", "options": [{"value": "mistral-nano", "name": "Nano"}, {"value": "mistral-flash", "name": "Flash"}]}]}, "models.list": {"models": [{"id": "auto"}, {"id": "m1", "name": "M1"}],
            "auto": {"tiers": [{"id": "balance", "status": {"enabled": True, "pickerVisible": True}}, {"id": "h", "displayName": "High", "status": {"enabled": False, "pickerVisible": True}},
            {"id": "h-max", "displayName": "Max", "status": {"enabled": False, "pickerVisible": True}}, {"id": "fast", "status": {"enabled": False, "pickerVisible": False}}]}},
            "account.getCurrentAuth": {"authInfo": {"copilotUser": {"access_type_sku": "free_limited_copilot", "copilot_plan": "individual"}}},
            "account.getQuota": {"quotaSnapshots": {"chat": {"entitlementRequests": 200, "remainingPercentage": 99.7, "resetDate": "2027-01-01T00:00:00.000Z"},
            "completions": {"entitlementRequests": 2000, "remainingPercentage": 5}, "premium_interactions": {"entitlementRequests": 0, "remainingPercentage": 0}}}}.get(m, {})})
"""))
real, used = p._rpc, []
def rpc(args, *a, **k): used.append(args); return real([sys.executable, fake, "f" if k.get("framed") else "l"], *a, **k)
p._rpc = rpc
i = p.ai_info("copilot", cfg, True); assert i["quota"]["plan"] == "免費版" and i["quota"]["limits"] == [{"label": "每月", "left": 99.7, "reset": 1798761600}] and [(m["id"], bool(m["locked"])) for m in i["models"]] == [("m1", False), ("h-max", True), ("h", True)], i
os.environ["VIBE_HOME"] = os.path.dirname(fake); assert p._mistral_locked() == []
cat = lambda *r: {"payload": {"models": [{"id": x, "label": x.upper(), "requires": q and {"kind": q}} for x, q in r]}}
json.dump({"old": {**cat(("mistral-old", "higher_plan")), "stored_at_timestamp": 1}, "new": {**cat(("mistral-nano", None), ("mistral-medium", None), ("zai-glm-flash", "higher_plan"), ("deepseek-v4", None), ("mistral-large", "higher_plan")), "stored_at_timestamp": 2}},
          open(os.path.join(os.path.dirname(fake), "model_catalog_cache.json"), "w"))
i = p.ai_info("mistral", cfg, True); assert [(m["id"], m.get("locked", False)) for m in i["models"]] == [("mistral-flash", False), ("mistral-nano", False), ("mistral-large", True), ("mistral-medium", True)], i   # v-medium：官方沒說要更高方案，但這個帳號的清單裡沒有；別家的（GLM、DeepSeek）不列
assert i["quota"]["limits"] == [{"label": "每月", "left": 58, "reset": 1796083200}] and used[-1][0].endswith("vibe-acp.exe"), i
p._left_cache.clear(); assert (p.quota_left("copilot", cfg), p.quota_left("mistral", cfg)) == (99.7, 58)
p._rpc = lambda args, *a, **k: real([sys.executable, fake, "l", "new"], *a, **k); assert p.mistral_usage(cfg) == [{"label": "每月", "left": 98.5, "reset": 1800576000}] and p.ai_info("mistral", cfg, True)["quota"]["plan"] == "免費版"; p._rpc = rpc   # 新版：有小數，用一點點也看得到
assert p._copilot_limits({"quotaSnapshots": {"chat": {"entitlementRequests": -1, "isUnlimitedEntitlement": True, "remainingPercentage": 100}, "premium_interactions": {"entitlementRequests": 300, "remainingPercentage": 0, "hasQuota": False}}})[0]["left"] == 0
t = time.time()
with rpc([], 20) as (send, wait, _): assert wait(send("die")) is None and wait(send("x")) is None and time.time() - t < 10   # 程式掛掉就不用等到逾時
print("PASS Copilot、Mistral 的 %")
order = lambda *ids: sorted(ids, key=p.model_iq, reverse=True) == list(ids)
assert order("opus", "fable", "sonnet", "haiku") and order("gpt-6.3-astra", "gpt-6.2-sol", "gpt-6.1-terra", "gpt-5.6-luna", "gpt-6-luna") and order("claude-opus-5.6", "claude-opus-5.5")
assert order("mistral-5-0-flash", "mistral-5-0-nano", "deepseek-v4-1-flash-1017", "zai-glm-5-3", "zai-glm-5-3-flash", "mistral-large-4-0") and order("hydrafusion-max", "hydrafusion")
assert order("gemini-helium-xhigh", "gemini-helium-high", "gemini-4-hydrogen-xhigh", "gemini-4-hydrogen-high", "gemini-helium-medium", "gemini-4-hydrogen-medium", "gemini-helium-low", "gemini-4-hydrogen-low"), "gemini 裡的 mini 不能當成小模型"; print("PASS 聰明的在上")
