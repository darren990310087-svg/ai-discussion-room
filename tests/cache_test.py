import os, sys, tempfile, time, json, subprocess
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"])
sys.path.insert(0, r"C:\claude\AI討論\app")
import storage, providers, engine, main
assert storage.APP_DIR.startswith(T)
seen = []; mode = [""]; cum = [0, 0, 0]
providers.find_codex = lambda p="": r"C:\x\codex.exe"; providers.find_claude = lambda p="": r"C:\x\claude.exe"
def ex(args, cancel=None, timeout=420, input=None, cwd=None, stdin=None, env=None):
    f = args[args.index("--system-prompt-file") + 1] if "--system-prompt-file" in args else None
    seen.append({"args": args, "input": input, "sys": open(f, encoding="utf-8").read() if f else None, "file": f})
    if "claude" in args[0]: return subprocess.CompletedProcess(args, 0, json.dumps({"result": "ok", "usage": {"input_tokens": 5, "cache_read_input_tokens": 1000}}), "")
    resume = "resume" in args
    if mode[0] == "gone" and resume: return subprocess.CompletedProcess(args, 1, '{"type":"error","message":"no rollout found"}', "")
    if mode[0] == "quota": return subprocess.CompletedProcess(args, 1, '{"type":"turn.failed","error":{"message":"You have hit your usage limit"}}', "")
    if not resume: cum[:] = [0, 0, 0]
    cum[0] += 100000; cum[1] += 90000 if resume else 0; cum[2] += 50
    open(args[args.index("-o") + 1], "w", encoding="utf-8").write("回答")
    return subprocess.CompletedProcess(args, 0, '{"type":"thread.started","thread_id":"T%d"}\n雜訊\n{"type":"turn.completed","usage":{"input_tokens":%d,"cached_input_tokens":%d,"output_tokens":%d}}' % (len(seen), *cum), "")
providers._exec = ex
M = providers.TASK_MARK; big = "背景" * 15000
# 1 ChatGPT：第二次接續同一段對話、只送任務；用量算這一次的
th = {}; r = providers.call_codex(big + M + "任務一", "題", {}, thread=th); assert r["in"] == 100000 and th["id"] == "T1" and big in seen[-1]["input"]
r = providers.call_codex(big + M + "任務二", "題2", {}, thread=th); a = seen[-1]; assert a["args"][1:3] == ["exec", "resume"] and a["args"][-2:] == ["T1", "-"] and big not in a["input"] and "任務二" in a["input"] and "題2" in a["input"]
assert r["in"] == 19000 and r["out"] == 50 and 'sandbox_mode="read-only"' in a["args"], r
r = providers.call_codex("換背景" + big + M + "任務三", "題3", {}, thread=th); assert "resume" not in seen[-1]["args"] and "換背景" in seen[-1]["input"]
mode[0] = "gone"; n = len(seen); r = providers.call_codex("換背景" + big + M + "任務四", "題4", {}, thread=th); assert len(seen) == n + 2 and big in seen[-1]["input"] and th["id"]
mode[0] = "quota"
try: providers.call_codex("換背景" + big + M + "五", "", {}, thread=th); assert 0
except providers.QuotaError: pass
mode[0] = ""; r = providers.call_codex("s", "p", {}); assert "resume" not in seen[-1]["args"] and r["text"] == "回答"; print("PASS codex thread")
# 2 Claude：背景放系統提示檔（用完刪掉）、任務移到後面、不載入外掛
providers.call_claude("題", big + M + "任務一", "opus"); a = seen[-1]; providers.call_claude("題2", big + M + "任務二", "opus"); b = seen[-1]
assert a["sys"] == b["sys"] == big and "任務一" in a["input"] and "任務二" in b["input"] and not os.path.exists(a["file"]) and a["args"][a["args"].index("--setting-sources") + 1] == ""
providers.call_claude("題", "短" + M + "任務", "opus"); a = seen[-1]["args"]; assert a[a.index("--system-prompt") + 1] == "短"; print("PASS claude file")
# 3 整場：每一輪的背景完全一樣，附加檔不在會變的那一段
U = {"sub": "t", "email": "", "name": "t", "picture": ""}; log = []; q = []
providers.configured = lambda *a: True; providers.quota_left = lambda a, *x, **k: q.append(a) or 50
def fake(ai, system, prompt, cfg, thread=None, **k):
    log.append((ai, system, prompt, thread is not None)); return {"text": '論點\n```json\n{"stance":"disagree","proposal":"%s","questions":[]}\n```' % os.urandom(20).hex(), "in": 1, "out": 1, "cost": 0}
providers.call = fake
def wait(i):
    e = time.time() + 15
    while (i in engine._running or i in engine._settling) and time.time() < e: time.sleep(.02)
    return storage.load_debate("t", i)
i = engine.start(U, "題目", "", [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": False, "max_rounds": 3, "files": [{"name": "a.html", "content": "檔案內容" * 9000, "truncated": False}]}); d = wait(i)
for ai in ("claude", "gpt"):
    mine = [x for x in log if x[0] == ai and M in x[1]]; assert len(mine) == 3 and len({x[1].rpartition(M)[0] for x in mine}) == 1 and all("檔案內容" in x[1] and "檔案內容" not in x[2] for x in mine) and all(x[3] == (ai == "gpt") for x in mine)
print("PASS stable background")
# 4 繼續討論：按下去不連線查額度
s = engine._session(U, i); q.clear(); s.over_cap(s.caps(), known=True); assert not q; slow = []
providers.refresh_left = lambda a, *x, **k: (slow.append(1), time.sleep(1.5), {z: 50 for z in a})[2]
t = time.time(); engine.extend(U, i, {}, 1); assert time.time() - t < 1, time.time() - t
s = engine._running[i]; saw = set()
while i in engine._running and "核對額度…" not in saw: saw.add(s.data["phase"]); time.sleep(.01)
assert "核對額度…" in saw, saw; wait(i); assert slow; print("PASS extend fast")
# 5 設定頁不能再改主畫面的選項
c = storage.load_config(); before = {k: c[k] for k in ("max_rounds", "token_budget", "quota_mode", "quota_pct")}; main.apply_settings(c, {"max_rounds": 8, "token_budget": 9000, "quota_mode": "tokens", "quota_pct": 99, "code_quota_pct": 30, "reply_words": 100})
assert {k: c[k] for k in before} == before and c["code_quota_pct"] == 30 and c["reply_words"] == 100; print("PASS settings")
print("ALL OK")
