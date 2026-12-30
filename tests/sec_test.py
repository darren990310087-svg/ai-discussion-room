import guard.sitecustomize  # noqa  單獨執行時也不碰真正的紀錄
import http.client, json, os, sys, tempfile, threading
sys.path.insert(0, r"C:\claude\AI討論\app")
import engine, main, providers  # noqa
providers.quota_left = lambda *a, **k: None   # 不讀真實帳號的額度
from http.server import ThreadingHTTPServer

ok = True
def check(name, cond):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name)

# 1) AI 寫檔規則
for rel, want in [("src/a.py", True), ("README.md", True), (".github/workflows/ci.yml", True),
                  (".git/hooks/pre-commit", False), (".vscode/tasks.json", False), ("a/.idea/x.xml", False),
                  ("tool.exe", False), ("x.lnk", False), ("CON.txt", False), ("nul", False), ("a.txt:evil", False),
                  ("a.txt.", False), ("../up.txt", False)]:
    check(f"safe_rel {rel} -> {want}", engine.safe_rel(rel) == want)
d = tempfile.mkdtemp()
txt = "".join(f"<<<FILE {p}>>>\nX\n<<<END>>>\n" for p in
              ["ok.py", ".git/hooks/pre-commit", "../escape.txt", os.path.join(d, "..", "abs.txt"), "bad.exe", "sub/ok2.js"])
w = engine.apply_file_blocks(d, txt)
check("apply_file_blocks only safe files " + str(w), sorted(w) == ["ok.py", "sub/ok2.js"])
check("nothing escaped", not os.path.exists(os.path.join(d, "..", "escape.txt")) and not os.path.exists(os.path.join(d, "..", "abs.txt")))

# 2) claude.cmd：系統提示不放命令列
seen = {}
class R: stdout = json.dumps({"result": "ok", "usage": {}}); stderr = ""; returncode = 0
def fake_run(args, **kw):
    seen["args"], seen["input"] = args, kw.get("input"); return R()
orig_run, orig_find = providers.subprocess.run, providers.find_claude
providers.subprocess.run = fake_run
orig_exec = providers._exec; providers._exec = lambda args, cancel=None, timeout=420, input=None, cwd=None, stdin=None, env=None: fake_run(args, input=input, cwd=cwd)
providers.find_claude = lambda p="": r"C:\x\claude.cmd"
providers.call_claude("問題 & calc", 'SYS "& calc.exe', "sonnet")
check("cmd: no --system-prompt arg", "--system-prompt" not in seen["args"] and not any("calc" in a for a in seen["args"]))
check("cmd: system in stdin", 'SYS "& calc.exe' in seen["input"])
providers.find_claude = lambda p="": r"C:\x\claude.exe"
providers.call_claude("q", "SYS", "sonnet", cwd=d, tools="write")
check("exe: --system-prompt kept", "--system-prompt" in seen["args"])
check("write: .git blocked", "Write(.git/**)" in seen["args"] and "Edit(.vscode/**)" in seen["args"] and "Write(**/.vscode/**)" in seen["args"])
providers.subprocess.run, providers.find_claude, providers._exec = orig_run, orig_find, orig_exec

# 3) 本機伺服器
srv = ThreadingHTTPServer(("127.0.0.1", 0), main.Handler)
port = srv.server_address[1]; main.STATE["port"] = port; main.STATE["user"] = {"sub": "sectest", "name": "t"}
threading.Thread(target=srv.serve_forever, daemon=True).start()
def req1(method, path, headers=None, body=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {"Host": f"127.0.0.1:{port}"}; h.update(headers or {})
    c.putrequest(method, path, skip_host=True)
    for k, v in h.items(): c.putheader(k, v)
    data = body.encode() if isinstance(body, str) else body
    if data is not None: c.putheader("Content-Length", str(len(data)))
    c.endheaders(data)
    r = c.getresponse(); b = r.read(); return r.status, dict(r.getheaders()), b
def req(*a, **k):
    for n in range(5):   # 伺服器拒絕後馬上關連線，電腦忙時回覆可能還沒讀到就斷了：重問，一定要拿到真正的回覆才算
        try: return req1(*a, **k)
        except ConnectionError:
            if n == 4: raise
T = {"X-Token": main.TOKEN}
s, h, _ = req("GET", "/")
check("index 200 + CSP", s == 200 and "script-src 'self'" in h.get("Content-Security-Policy", "") and h.get("X-Frame-Options") == "DENY")
check("rebinding host blocked (static)", req("GET", "/", {"Host": f"evil.com:{port}"})[0] == 403)
check("rebinding host blocked (api)", req("POST", "/api/beat", dict(T, Host=f"evil.com:{port}"), "{}")[0] == 403)
check("no token blocked", req("POST", "/api/beat", {}, "{}")[0] == 403)
check("wrong token blocked", req("POST", "/api/beat", {"X-Token": "x" * 32}, "{}")[0] == 403)
check("foreign origin blocked", req("POST", "/api/beat", dict(T, Origin="https://evil.com"), "{}")[0] == 403)
check("own origin ok", req("POST", "/api/beat", dict(T, Origin=f"http://127.0.0.1:{port}"), "{}")[0] == 200)
check("huge body refused", req("POST", "/api/beat", dict(T, **{"Content-Length": str(main.MAX_BODY + 1)}), None)[0] == 400)
check("path traversal", req("GET", "/..%2f..%2fmain.py")[0] == 404 and req("GET", "/../main.py")[0] == 404)
import tempfile; near, was = tempfile.mkdtemp(), main.UI_DIR; main.UI_DIR = os.path.join(near, "ui")
for n in ("ui", "ui2"): os.makedirs(os.path.join(near, n)); open(os.path.join(near, n, "x.js"), "w").write("1")
check("sibling folder with a similar name", req("GET", "/x.js")[0] == 200 and req("GET", "/../ui2/x.js")[0] == 404 and req("GET", "/..\\ui2\\x.js")[0] == 404); main.UI_DIR = was
shown = []; main.loginwin.show = lambda url, **k: shown.append(url)   # 不會真的打開
for bad in ("file:///C:/Windows/System32/calc.exe", "https://claude.ai.evil.com/", "http://claude.ai/", "javascript:alert(1)", ""): req("POST", "/api/open-url", T, json.dumps({"url": bad}))
check("open-url not whitelisted ignored " + str(shown), not shown)
req("POST", "/api/open-url", T, json.dumps({"url": "https://claude.ai/x"})); check("open-url whitelisted opened", shown == ["https://claude.ai/x"])
srv.shutdown()
print("ALL OK" if ok else "SOME FAILED")
