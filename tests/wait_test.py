"""等 AI 回答：時間到還連著就再等一次；斷線接不回來就直接退出；看不到連線的照樣再等一次。AI 都是假的。"""
import os, socket, sys, tempfile, threading, time
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"]); sys.path.insert(0, r"C:\ciaude\AI討論\app")
import engine as e, providers as p, re, storage
assert storage.APP_DIR.startswith(T); p.configured = lambda *a: True; p.quota_left = lambda *a, **k: None
U = {"sub": "t", "email": "", "name": "t", "picture": ""}; me = threading.get_ident

# 1 真的程式：連線是「子程式」開的也看得到；斷線後看不到；掛斷時 _exec 丟 LostError
srv = socket.create_server(("127.0.0.1", 0)); kid = f"import socket,time;s=socket.create_connection(('127.0.0.1',{srv.getsockname()[1]}));s.recv(1);s.close();time.sleep(60)"
args = [sys.executable, "-c", f"import subprocess,sys;subprocess.run([sys.executable,'-c',{kid!r}])"]; got, tid = [], []
def ask():
    tid.append(me())
    try: p._exec(args, None, 60, input=None, stdin=None)
    except p.ProviderError as x: got.append(x)
th = threading.Thread(target=ask); th.start(); conn = srv.accept()[0]
assert not p.online(tid[0])   # 電腦自己連自己的不算
keep, p._LOCAL = p._LOCAL, re.compile(r"0\.0\.0\.0|\[::\]"); assert p.online(tid[0]) and not p.online(me())
conn.close(); time.sleep(.5); assert th.is_alive() and not p.online(tid[0]); p.hang_up(tid[0]); th.join(15)
p._LOCAL = keep; assert not p._live and not p._lost and [type(x) for x in got] == [p.LostError], got; print("PASS connection seen through child processes, hang up")

# 2 討論：連線在 → 再等一次；斷線 → 約 15 秒接不回來就退出；中間接回來就不退出；看不到連線 → 照樣再等
e.NET_GAP = .05; e.WAIT = 1; net, cut, phases = {}, [], []
ident = {}; real_online = p.online; p.online = lambda t: net[ident[t]]() if t in ident else False
p.hang_up = lambda t: cut.append(ident[t])
def session(): return e.Session(U, "題目", "", [{"ai": a} for a in ("claude", "gpt", "gemini")], {}, storage.load_config())
def talk(ai, f, secs, wait=1):
    s = session(); s.data["phase"] = "第 1 輪"; cut.clear(); phases.clear(); net[ai] = f
    def call(*a, timeout, **k):
        ident[me()] = ai; end = time.time() + secs
        while time.time() < end and not cut: phases.append(s.data["until"][ai] - time.time()); time.sleep(.02)
        phases.append(timeout)
        if cut: raise p.LostError("連線斷了，接不回來")
        return {"text": "好", "in": 1, "out": 1, "cost": 0}
    p.call = call
    global t0; t0 = time.time()   # 建立討論可能要一下子，從真的開始等才計時
    try: s.call(ai, "", "", wait=wait)
    except p.SlowError as x: assert s.let_go(ai, x) and s.data["left"][ai] == "連線斷了，接不回來", s.data["left"]
    assert s.data["until"][ai] == 0 and s.data["phase"] == "第 1 輪", s.data; return s   # 答完或退出就不再倒數
s = talk("gpt", lambda: True, .6); assert s.data["step_max"]["gpt"] == 2; assert not cut and phases[-1] == 2 and 1.7 < phases[0] <= 2 and 1.2 < phases[-2] < 1.6, phases   # 從兩倍的時間開始倒數
talk("gpt", lambda: True, 1.6); assert not cut and 0 < phases[-2] < .6, phases[-2]; print("PASS still thinking: wait once more, counting down")
s = talk("gpt", lambda: time.time() - t0 < .5, 9); assert cut == ["gpt"] and time.time() - t0 < 3 and "gpt" not in s.ais(); print("PASS disconnected: dropped at once")
talk("gpt", lambda: not .9 < time.time() - t0 < 1.1, 1.7); assert not cut; print("PASS reconnected: stays")
talk("gpt", lambda: True if time.time() - t0 < .5 else None, 1.7); assert not cut; keep = p.subprocess.run   # 查詢工具自己失敗：不知道，不能當成斷線把 AI 踢掉
def broken(*a, **k): raise p.subprocess.TimeoutExpired("netstat", 15)
p._live[1] = 77; p.subprocess.run = broken; assert real_online(77) is None; p.subprocess.run = lambda *a, **k: __import__("types").SimpleNamespace(stdout=""); assert real_online(77) is None; p._live.pop(1); assert real_online(77) is False; p.subprocess.run = keep; print("PASS unknown is not disconnected")
talk("gpt", lambda: False, 1.6); assert not cut; print("PASS connection never seen: not dropped")

# 3 時間對不對，用在哪裡
e.WAIT = 90; s = session(); assert s.patience("gpt") == 120 and s.patience("grok") == 180 and s.patience("claude", read=True) == 240 and e.IMAGE_WAIT == 150
# 長文字題目：討論時多等一點（中 5 分鐘）；提問階段和其他題目不變
def wait_for(topic, stage="debate", ai="gpt", **cfg): s = session(); s.cfg.update({"gpt_effort": "medium", **cfg}); s.data.update(topic=topic, stage=stage); return s.patience(ai) * 2
assert all(wait_for(x) == 300 for x in ("20頁報告pptx期末使用", "把這個檔案做成PPT", "用word做一份說明", "寫一篇文案", "幫我改Word文檔", "make slides"))
assert all(wait_for(x) == 180 for x in ("password 忘記了怎麼辦", "這段程式有沒有錯", "2+2 等於多少")) and wait_for("做簡報", "analysis") == 180 and wait_for("做簡報", ai="grok") == 360; print("PASS long text gets 5 minutes")
# 一次問很多題也是 5 分鐘；題數不夠、同一行又有編號又有問號，不能多算
many = lambda n, f="{}. 甲是多少？": "請回答\n" + "\n".join(f.format(i) for i in range(1, n + 1))
assert all(wait_for(x) == 300 for x in (many(8), many(20, "第{}題 甲乙哪個大"), many(9, "（{}）說明甲"), many(8, "甲{}是什麼？"), many(8).replace("\n", "\r\n"))), "many"
assert all(wait_for(x) == 180 for x in (many(7), many(9, "{}.5 公斤"), many(9, "20{} 年"))); print("PASS many questions get 5 minutes")
# 思考強度越高等越久；寫在模型名稱裡的（Gemini）也算，而且比另外設定的優先；只剩兩個 AI 時一樣照比例
assert [wait_for("2+2", gpt_effort=x) for x in ("low", "medium", "high", "xhigh", "max", "")] == [120, 180, 240, 300, 360, 240]
gem = lambda m, **k: wait_for("2+2", ai="gemini", gemini_auth="cli", gemini_cli_model=m, **k); assert [gem("gemini-helium-low"), gem("gemini-4-neon-high"), gem("gemini-4-neon-high", gemini_effort="low"), gem("")] == [120, 240, 240, 240]
assert wait_for("做簡報", gpt_effort="low") == 200 and wait_for("做簡報", gpt_effort="max") == 600 and wait_for("2+2", ai="mistral") == 180
s = session(); s.drop("claude", "測試"); assert s.patience("gpt") * 2 == 480; s.cfg["gpt_effort"] = "max"; assert s.patience("gpt") * 2 == 720; print("PASS waiting time follows the thinking level")

# 4 Gemini 邊寫邊交：看得懂結果；時間到或斷線時，寫好的部分拿得回來（2026-12-24 真的發生過：20 頁寫到第 17 頁，整份丟掉）
import json, subprocess, types
ev = lambda kind, **k: json.dumps({"event": kind, kind: k}, ensure_ascii=False); say = lambda t, state="ACTIVE": ev("step_update", step_type="agent_response", state=state, text_delta=t)
stream = [ev("init", model="g"), ev("step_update", step_type="user_input"), say("我先讀取 prompt.txt"), ev("step_update", step_type="tool", tool_name="read_file"), say("第一段，"), say("第二段")]
end_line = ev("result", status="SUCCESS", response="完整答案\n", usage={"input_tokens": 7, "output_tokens": 3}); real_exec = p._exec; p.find_agy = lambda *a: "agy.exe"
def agy(out, exc=None, rc=0):
    def ex(args, *a, **k):
        assert args[args.index("--output-format") + 1] == "stream-json"
        if exc: exc.output = out; raise exc
        return types.SimpleNamespace(stdout=out, stderr="", returncode=rc)
    p._exec = ex; return p.call_agy("s", "q", {})
r = agy("\n".join([*stream, end_line])); assert (r["text"], r["in"], r["out"]) == ("完整答案", 7, 3), r
assert agy('{"response":"舊版","status":"SUCCESS"}')["text"] == "舊版" and agy("純文字")["text"] == "純文字" and agy("\n".join(stream))["text"] == "第一段，第二段"
for exc, kind in ((subprocess.TimeoutExpired("x", 1), p.SlowError), (p.LostError("連線斷了，接不回來"), p.LostError)):
    try: agy("\n".join(stream) + '\n{"event":"step_up', exc); raise SystemExit("應該要報錯")
    except p.SlowError as x: assert type(x) is kind and x.partial == "第一段，第二段", x.partial
p._exec = real_exec; print("PASS gemini stream")

# 5 討論：沒寫完的留給大家參考，但不算表態；已經交了答案、只是修正時太慢 → 用已經交的，不退出
def slow(text): x = p.SlowError("回應逾時"); x.partial = text; return x
def talk3(first):
    seen, left = [], list(first)
    def call(ai, system, prompt, cfg, **k):
        seen.append((ai, prompt)); r = {"in": 1, "out": 1, "cost": 0}
        if "會議書記" in system: return {**r, "text": "【答案】好\n需要寫程式：否"}
        if ai == "gemini" and left:
            x = left.pop(0)
            if isinstance(x, Exception): raise x
            return {**r, "text": x}
        j = {"proposal": f"{ai} 的答案"} if "第一輪" in system else {"stance": "disagree", "proposal": "共同答案"} if ai == "claude" else {"stance": "agree", "proposal": "同上"}
        return {**r, "text": f"理由\n```json\n{json.dumps(j, ensure_ascii=False)}\n```"}
    p.call = call; i = e.start(U, "題目", "", [{"ai": a} for a in ("claude", "gemini", "gpt")], {"clarify": False, "max_rounds": 2, "quota_mode": "tokens"}); end = time.time() + 30
    while (i in e._running or i in e._settling) and time.time() < end: time.sleep(.02)
    d = storage.load_debate("t", i); assert not d["error"], d["error"]; return d, [m for m in d["messages"] if m["kind"] == "debate" and m["agent"] == "gemini"], seen
LONG = "第十七頁的內容。" * 60
d, m, seen = talk3([slow(LONG)]); assert len(m) == 1 and m[0]["cut"] and m[0]["stance"] == "open" and "只寫到這裡" in m[0]["body"] and "已經寫好的部分有留下來" in d["left"]["gemini"], (m, d["left"])
assert d["status"] == "consensus" and [("第十七頁" in q, "沒寫完的觀點" in q) for a, q in seen if a == "claude"][1] == (True, True) and "第十七頁" in seen[-1][1] and all(x["proposal"] != LONG for x in d["messages"] if x.get("agent") == "gpt" and x["kind"] == "debate")
d, m, _ = talk3([slow('理由\n```json\n{"proposal": "' + LONG + '\\n第十八頁')]); assert m[0]["cut"] and m[0]["body"].startswith("理由") and m[0]["proposal"].endswith("\n第十八頁") and "json" not in m[0]["body"]
d, m, _ = talk3([slow("太短")]); assert not m and "等了 4 分鐘還沒答完" in d["left"]["gemini"]
DONE = '理由\n```json\n{"proposal": "我交的答案", "claims": [{"text": "有三成", "source": "使用者", "quote": "去年成長了三成"}]}\n```'
for x in (slow(""), p.QuotaError("額度用完了"), p.ProviderError("壞了")):
    d, m, _ = talk3([DONE, x]); assert m[0]["proposal"] == "我交的答案" and not m[0].get("cut") and m[0]["claims"][0]["why"] and "gemini" not in d["left"], (x, m, d["left"])
d, m, _ = talk3([slow(DONE)]); assert m[0]["proposal"] == "我交的答案" and not m[0].get("cut") and "gemini" not in d["left"]; print("PASS nothing already written is lost")
print("ALL OK")
