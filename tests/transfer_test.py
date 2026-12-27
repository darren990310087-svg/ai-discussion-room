# 下載 → 另一台電腦匯入：內容完整、不會蓋掉既有的、壞檔和惡意檔擋得住、匯入後能接著討論
import sys, os, json, time, tempfile, copy
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine, providers, storage
providers.configured = lambda *a, **k: True; providers.quota_left = lambda *a, **k: 80
providers.call = lambda ai, system, prompt, cfg, **k: {"text": "【答案】整合答案" if "會議書記" in system else f'x\n```json\n{{"stance":"disagree","proposal":"{ai} {time.time()}"}}\n```', "in": 1, "out": 1, "cost": 0}
A, B, T = {"sub": "a"}, {"sub": "b"}, tempfile.mkdtemp()
def wait(u, i):
    end = time.time() + 60
    while (i in engine._running or i in engine._settling) and time.time() < end: time.sleep(.02)
    d = storage.load_debate(u["sub"], i); assert not d.get("error"), d["error"]; return d
def put(d, name="x.json"):
    p = os.path.join(T, name); open(p, "w", encoding="utf-8").write(d if isinstance(d, str) else json.dumps(d, ensure_ascii=False)); return p
def bad(d):
    n = len(storage.list_debates("b"))
    try: engine.import_file(B, put(d))
    except ValueError as e: assert "x.json" in str(e); assert len(storage.list_debates("b")) == n; return
    raise SystemExit(f"FAIL 沒擋 {str(d)[:80]}")

i = engine.start(A, '題目 <b>"a" & b</b>', "", [{"ai": "claude", "cap_pct": 50}, {"ai": "gpt", "cap_pct": 50}],
                 {"clarify": False, "max_rounds": 2, "quota_mode": "percent", "files": [{"name": "a.txt", "content": "<內容>", "path": r"C:\secret.txt"}]})
src = wait(A, i); out = engine.export(A, i)
assert out["files"] == [{"name": "a.txt", "content": "<內容>"}] and "secret" not in json.dumps(out); print("PASS 下載不含本機位置")

assert engine.import_file(B, put(out)) is True and engine.import_file(B, put(out)) is False
got = storage.load_debate("b", i); assert got["topic"] == src["topic"] and got["messages"] == src["messages"] and got["final"] == src["final"]
print("PASS 匯入內容完整、重複匯入會略過")

engine.extend(B, i, {}, 1); more = wait(B, i); assert len(more["messages"]) > len(src["messages"])
assert engine.import_file(B, put(out)) is True and storage.load_debate("b", i) == more and len(storage.list_debates("b")) == 2
print("PASS 能接著討論、舊檔不會蓋掉新的")

for x in ("不是 json", "[]", "{}", {**out, "id": "../../evil"}, {**out, "created": "x"}, {**out, "messages": ["x"]}, {**out, "participants": []}, {**out, "usage": 1}, {**out, "topic": None}): bad(x)
print("PASS 壞檔擋下")

evil = copy.deepcopy(out); evil.update(id="0123456789ab", status="<img src=x>", folder=r"C:\Windows")
evil["files"][0]["path"] = r"C:\secret.txt"; evil["quota"]["used"]["claude"] = '"><img>'; evil["usage"]["claude"]["in"] = "<i>"
evil["code"] = {"folder": r"C:\Windows", "status": "limit"}; evil["stage"] = "code_done"
engine.import_file(B, put(evil)); d = storage.load_debate("b", "0123456789ab")
assert d["folder"] == "" and not d["code"] and d["stage"] == "done" and "path" not in d["files"][0]
assert not any(c in json.dumps([d["status"], d["quota"], d["usage"]]) for c in "<>") ; print("PASS 惡意檔清理")

run = {**copy.deepcopy(out), "id": "abcdefabcdef", "stage": "debate", "status": "running", "final": None}
engine.import_file(B, put(run)); d = storage.load_debate("b", "abcdefabcdef"); assert d["stage"] == "done" and d["status"] == "stopped"; print("PASS 還在跑的標記為停止")
