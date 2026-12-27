"""專案裡可能有密碼的檔案：AI 看不到內容、也不能改。紀錄檔被鎖住時會多等一下，還是不行就說得清楚。用假 AI。"""
import ctypes, os, sys, tempfile, threading, time
from unittest import mock
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"])
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine as e, providers as p, storage
assert storage.APP_DIR.startswith(T)

# 1. 哪些算：漏掉會把密碼送出去；誤擋會讓 AI 做不了事
KEY = "zQ7" + "-x9Kp2$LmW"   # 假的。真的 AI 測過才發現：有 - 的（例如 UUID）以前認不出來
yes = [(".env", ""), (".env.local", ""), ("a/credentials.json", "{}"), ("my-secrets.yml", ""), ("server.pem", ""), ("id_rsa", ""), ("client_secret_123.json", ""),
       ("config.json", '{"db": {"password": "%s"}}'), ("config.json", '{"apiKey": "%s"}'), ("config.json", '{"password": "skyblueocean"}'), ("app.ini", "DB_PASSWORD = %s!"), ("a.yml", "api_key: %s"),
       ("a.yml", "url: postgres://bob:pw@db/x"), ("web.config", '<add key="ApiKey" value="%s" />'), ("web.config", '<c s="Server=x;Password=%s;" />'), ("a.xml", "<password>%s</password>"),
       ("x.toml", 'k = "sk-abcdefghijklmnopqrstuvwx"'), ("a.json", '{"access_token":"ya29.%s"}'), ("a.json", '{"password": "12345678"}'), ("a.json", '{"secret_key": "a/b+c=%s"}'),
       ("a.json", '{"api_key": "3f2b8c1e-77aa-4d0e-9b51-0c6de2f1a9b7"}'), ("a.json", '{"password": "admin"}'), ("a.yml", "password: 1234"), ("a.yml", "password: 'Pa$$w0rd'"), ("a.ini", "passphrase=ab[c]d,e"), ("a.json", '{"Authorization": "Basic%s"}'), ("a.json", '{"db_password": "a(b)c#1"}'),
       (".npmrc", ""), ("帳號密碼.txt", ""), ("我的密碼.xlsx", ""), ("passwords.csv", "")]
no = [("package.json", '{"dependencies": {"js-tokens": "^4.0.0 || ^5", "jsonwebtoken": "^9.0.2-beta.1"}}'), ("config.json", '{"max_tokens": 100000000, "token_url": "https://a.tw/oauth/token", "theme": "dark"}'),
      ("zh.json", '{"password": "密碼", "passwordHint": "至少八個字元並包含數字喔", "forgotPassword": "Forgot password?", "tokenExpired": "Unauthorized", "password_label": "Password"}'), ("en.json", '{"password": "Password"}'),
      ("tokens.json", '{"color": {"primary": "#ffcc00aa"}}'), (".env.example", "KEY=your_key_here"), ("config.json", '{"api_key": "your_api_key_here", "password": "", "secret": null}'), ("tokenizer_config.json", '{"tokenizer_class": "wordpiece-v1"}'),
      ("a.yml", "password: ${DB_PASSWORD}"), ("a.yml", "password: $DB_PASSWORD"), ("a.yml", "password: {{ vault }}"), ("schema.json", '{"password": "string", "token_type": "Bearer", "secretName": "db-login-1", "save_password": true}'), ("a.yml", "max_tokens: 100000\ntoken_count: 5000"), ("ja.json", '{"password": "パスワード"}'), ("密碼規則說明.md", ""), ("tokens.css", ""), ("a.json", '{"max_tokens":1000}'), ("a.json", '{"save_password":true}'), ("w.yml", "id-token: write"), ("a.py", "password = '%s'"), ("package-lock.json", '{"node_modules/jsonwebtoken": {"version": "9.0.2", "integrity": "sha512-abc123=="}}')]
for want, rows in ((True, yes), (False, no)):
    for n, t in rows: assert e._secret(n, t.replace("%s", KEY)) is want, (want, n, t)
print("PASS which files")

# 2. 摘要、指定看檔案、搜尋、變更清單都看不到；一般設定檔照樣看得到
F = os.path.join(T, "p"); os.makedirs(os.path.join(F, "sub"))
def put(n, t):
    with open(os.path.join(F, n), "w", encoding="utf-8", newline="") as f: f.write(t)
def get(n):
    with open(os.path.join(F, n), encoding="utf-8") as f: return f.read()
SEC = '{"db": {"password": "%s"}}\n' % KEY
put("config.json", SEC); put(".env", f"API_KEY={KEY}\n"); put("sub/settings.yml", f"api_key: {KEY}\n"); put("theme.json", '{"color": "藍色"}\n'); put("main.py", "print('嗨')\n")
snap = e.snapshot(F); dig = e.project_digest(F)
seen = [dig, *(e.read_project(F, x)[1] for x in ("config.json", "config.json:1-9", ".env", "sub/settings.yml", "?" + KEY[:6], "?password"))]
assert not any(KEY in x for x in seen) and "藍色" in dig and "config.json" in dig and "可能有密碼" in dig and "可能有密碼" in seen[1] and "嗨" in e.read_project(F, "main.py")[1], seen
put("config.json", SEC.replace("db", "db2")); put("sub/settings.yml", "api_key:\n"); put("theme.json", '{"color": "紅色"}\n')
d, ch = e.diff_against(F, snap); assert KEY not in d and "紅色" in d and {x["path"] for x in ch} == {"config.json", os.path.join("sub", "settings.yml"), "theme.json"}, d
print("PASS contents hidden")

# 3. 不能重寫（它看不到原本的內容，一定會把密碼弄丟）；新的檔案可以建
put("config.json", SEC); B = lambda n, t: f"<<<FILE {n}>>>\n{t}\n<<<END>>>\n"; blocked = []
got = e.apply_file_blocks(F, B("config.json", "{}") + B("theme.json", "{}") + B("new.json", '{"password": "%s"}' % KEY), [], blocked, [])
assert got == ["theme.json", "new.json"] and blocked == ["config.json"] and get("config.json") == SEC; print("PASS not overwritten")

# 4. Claude 會自己打開檔案：要把這些檔案列給它的程式擋；檔名有特殊符號也不能變成別的指令
seen = {}
def run(args, *a, **k): seen["a"] = args; return mock.Mock(stdout='{"type":"result","result":"x","usage":{}}', stderr="", returncode=0)
put("a & b(1).json", SEC); put("sub/settings.yml", f"api_key: {KEY}\n"); U ={"sub": "s", "email": "", "name": "t", "picture": ""}
s = e.Session(U, "題目", F, [{"ai": "claude"}, {"ai": "gpt"}], {}, storage.load_config())
with mock.patch.object(p, "_exec", run), mock.patch.object(p, "find_claude", lambda *a: "claude.exe"):
    for tools in ("read", "write", ""):
        s.call("claude", "s", "q", tools=tools, cwd=F, edited={} if tools == "write" else None); a = seen["a"]
        no = a[a.index("--disallowedTools") + 1:] if "--disallowedTools" in a else []
        if not tools: assert not no; continue
        assert {"Read(config.json)", "Read(.env)", "Read(sub/settings.yml)", "Read(**/.env)", "Read(a???b?1?.json)"} <= set(no) and "Read(theme.json)" not in no and ("Write(.git/**)" in no) == (tools == "write") and all("(" in x for x in no), no
print("PASS claude cannot open them")

# 5. 紀錄檔被別的程式鎖住：短的等得過去；一直鎖著要用看得懂的話說
K = ctypes.windll.kernel32; K.CreateFileW.restype = ctypes.c_void_p
s.save(); f = os.path.join(storage.user_dir("s"), s.data["id"] + ".json"); lock = lambda: ctypes.c_void_p(K.CreateFileW(f, 0x80000000, 1, None, 3, 0, None))
h = lock(); threading.Timer(3, K.CloseHandle, (h,)).start(); s.data["topic"] = "改過"; t0 = time.time(); s.save(); assert time.time() - t0 > 2 and storage.load_debate("s", s.data["id"])["topic"] == "改過"
h = lock()
try:
    with mock.patch.object(storage.time, "sleep", lambda n: None): s.save()
    raise SystemExit("應該要說存不進去")
except PermissionError as x: assert "被別的程式鎖住" in str(x) and "WinError" not in str(x), x
finally: K.CloseHandle(h)
# 突然斷電：一定要先確定寫進硬碟，才能替換掉舊的
order = []; sync, rep = os.fsync, os.replace
with mock.patch.object(os, "fsync", lambda n: (order.append("fsync"), sync(n))), mock.patch.object(os, "replace", lambda a, b: (order.append("replace"), rep(a, b))):
    s.save(); e._write_json(os.path.join(T, "x.json"), {}); e._put_file(os.path.join(F, "main.py"), b"1\n")
assert order == ["fsync", "replace"] * 3, order
print("PASS locked record, write order\nALL OK")
