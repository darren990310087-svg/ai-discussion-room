import os, sys, tempfile
os.environ["APPDATA"] = tempfile.mkdtemp(); sys.path.insert(0, r"C:\ciaude\AI討論\app")
import providers as p
# 型號名稱已經帶思考強度時不能再加 --effort，沒帶的要加
p.find_agy = lambda *a: "agy.exe"
class R: returncode = 0; stdout = '{"status":"SUCCESS","response":"x"}'; stderr = ""
seen = []
p._exec = lambda a, *x, **k: (seen.append(a), R())[1]
want = {"gemini-helium-high": False, "gemini-4-hydrogen-low": False, "gemini-x-medium": False, "": True, "gemini-custom": True}
for m in want: p.call_agy("s", "q", {"gemini_cli_model": m})
assert len(seen) == len(want)
for (m, add), a in zip(want.items(), seen): assert ("--effort" in a) == add, (m, a)
print("PASS")

# Grok：也要少想一點、只留讀檔工具，並讀真實用量；舊版只有純文字時照舊
import json, types
p.find_grok = lambda *a: r"C:\x\grok.exe"; got = []
def grok(out, q="題目", rc=0, **k):
    p._exec = lambda a, *x, **kw: got.append(a) or types.SimpleNamespace(stdout=out, stderr="", returncode=rc)
    return p.call_grok("規則", q, {}, **k)
J = lambda **k: json.dumps({"text": "答案", "stopReason": "end_turn", "is_error": False, "usage": {"input_tokens": 7000, "cache_read_input_tokens": 1000, "output_tokens": 300, "reasoning_tokens": 200}, **k}, ensure_ascii=False)
r = grok(J()); assert (r["text"], r["in"], r["out"]) == ("答案", 7100, 300), r
a = got[-1]; assert a[a.index("--reasoning-effort") + 1] == "low" and a[a.index("--tools") + 1] == "read_file" and "--disable-web-search" in a
grok(J(), web=True); assert "--tools" not in got[-1] and "--disable-web-search" not in got[-1]
assert grok('答案 {"stance":"agree"}')["text"] == '答案 {"stance":"agree"}' and grok('{"stance":"agree","proposal":"p"}')["text"].startswith('{"stance"')
assert grok(J(text="prompt.txt 是題目檔\n第二行"))["text"] == "prompt.txt 是題目檔\n第二行" and grok(J(text="我先讀取 prompt.txt\n答案"), "長" * 30000)["text"] == "答案"
for bad in ((J(text=""), 0), (J(is_error=True, error="壞了"), 0), ("", 1)):
    try: grok(bad[0], rc=bad[1])
    except p.ProviderError: pass
    else: raise AssertionError(bad)
print("PASS grok")

# Mistral、Copilot：完整題目從標準輸入送、不能動手的工具都關掉、讀真實用量；失敗要說清楚
p.find_mistral = lambda *a: r"C:\x\vibe.exe"; p.find_copilot = lambda *a: r"C:\x\copilot.exe"; sent = []
def run(fn, files, out="答案", rc=0, err="", **k):
    def ex(a, *x, **kw):
        sent.append((a, kw["input"])); assert os.listdir(kw["cwd"]) == []   # 空資料夾
        for n, j in files.items(): json.dump(j, open(os.path.join(kw["cwd"], n), "w"))
        return types.SimpleNamespace(stdout=out, stderr=err, returncode=rc)
    p._exec = ex; r = fn("規則", "題目" * 30000, {"copilot_cli_model": "m1"}, **k); assert "規則" in sent[-1][1] and "題目" * 30000 in sent[-1][1]; return r, sent[-1][0]
M = {"export.json": {"usage": {"input_tokens": 1000, "cached_input_tokens": 500, "output_tokens": 30}}}
C = {"usage.json": {"tokenDetails": {"input": {"tokenCount": 900}, "cache_read": {"tokenCount": 1000}, "cache_write": {"tokenCount": 50}, "output": {"tokenCount": 7}}}}
r, a = run(p.call_mistral, M); assert (r["text"], r["in"], r["out"]) == ("答案", 550, 30) and a[a.index("--disabled-tools") + 1] == "*" and a[a.index("--approval-policy") + 1] == "ask", (r, a)
r, a = run(p.call_mistral, {}, web=True); assert a[a.index("--enabled-tools") + 1] == "web_search" and "--disabled-tools" not in a and r["in"] > 60000   # 沒有用量就用字數估算
# 官方工具來不及啟動：再試一次就好了照常回答；兩次都不行要說清楚
def slow(n): p._exec = lambda a, *x, **k: tries.append(1) or types.SimpleNamespace(stdout="" if len(tries) <= n else "答案", stderr="Error: The app-server did not start within 120s." if len(tries) <= n else "", returncode=int(len(tries) <= n)); return p.call_mistral("s", "q", {})
tries = []; assert slow(1)["text"] == "答案" and len(tries) == 2
tries = []
try: slow(9)
except p.SlowError as e: assert "太忙" in str(e) and len(tries) == 2
else: raise AssertionError("沒有報錯")
# 思考強度：官方清單有列 low 的模型才送；沒列的、沒選模型的、讀不到清單的照舊
os.environ["VIBE_HOME"] = tempfile.mkdtemp(); cat = os.path.join(os.environ["VIBE_HOME"], "model_catalog_cache.json")
def think(model): p._exec = lambda a, *x, **k: sent.append((a, "")) or types.SimpleNamespace(stdout="答案", stderr="", returncode=0); p.call_mistral("s", "q", {"mistral_cli_model": model}); a = sent[-1][0]; return a[a.index("--thinking") + 1] if "--thinking" in a else ""
assert think("nano") == ""
def pick(model, **k): p._exec = lambda a, *x, **kw: sent.append((a, "")) or types.SimpleNamespace(stdout="答案", stderr="", returncode=0); p.call("mistral", "s", "q", {"mistral_cli_model": model, "mistral_effort": "high"}, **k); a = sent[-1][0]; return a[a.index("--thinking") + 1] if "--thinking" in a else ""
json.dump({"k": {"stored_at_timestamp": 1, "payload": {"models": [{"id": "nano", "parameters": {"reasoning": ["low", "high"]}}, {"id": "medium", "parameters": {"reasoning": ["none", "high"]}}, {"id": "old", "requires": "pro"}, "壞"]}}}, open(cat, "w"))
assert [think(m) for m in ("nano", "medium", "old", "新的", "")] == ["low", "", "", "", ""] and [m["id"] for m in p._mistral_locked()] == ["old"]
assert pick("nano") == "high" and pick("medium") == "high" and pick("old") == "" and pick("nano", effort="low") == "low"   # 使用者選的強度；小雜事還是 low
r, a = run(p.call_copilot, C); assert (r["text"], r["in"], r["out"]) == ("答案", 1050, 7) and "--available-tools=view" in a and "--model=m1" in a and "--no-custom-instructions" in a, (r, a)
r, a = run(p.call_copilot, {}, web=True); assert "--available-tools=view,web_fetch" in a and "--allow-tool=url" in a and r["in"] > 60000
for fn in (p.call_mistral, p.call_copilot):
    for kw, want in (({"rc": 1, "err": "Please sign in first"}, "尚未登入"), ({"rc": 2, "err": "429 rate limit"}, "用完"), ({"out": ""}, "錯誤")):
        try: run(fn, {}, **kw)
        except p.ProviderError as e: assert want in str(e), e
        else: raise AssertionError((fn, kw))
# 連不上 GitHub 要模型清單：再試一次就好了照常回答；兩次都不行算暫時斷線，其他 AI 才能繼續
def cut(n): p._exec = lambda a, *x, **k: tries.append(1) or types.SimpleNamespace(stdout="" if len(tries) <= n else "答案", stderr="Error: Model catalog request timed out after 30000ms\n\nCopilot could not connect to the Copilot API to retrieve the list of available models.\n" + "x" * 250 if len(tries) <= n else "", returncode=int(len(tries) <= n)); return p.call_copilot("s", "q", {})
tries = []; assert cut(1)["text"] == "答案" and len(tries) == 2
tries = []
try: cut(9)
except p.LostError as e: assert "連不上" in str(e) and len(tries) == 2
else: raise AssertionError("沒有報錯")
print("PASS mistral copilot")
