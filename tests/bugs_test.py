"""2026-12-28 全面審核找到的錯，一個一段。AI、網頁、ego 都是假的。每一段各自跑，最後一次列出沒過的。"""
import email.message, filecmp, gzip, http.client, io, json, os, re, socket, subprocess, sys, tempfile, threading, time, types, urllib.request, xml.etree.ElementTree as ET, zipfile
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"])
APP = os.environ.get("CMA_APP") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"); sys.path.insert(0, APP)
import bulk, convert, engine as e, gate, main, office, phone, providers as P, sheets, sitecheck, storage, syntaxcheck, websearch
assert storage.APP_DIR.startswith(T)
os.makedirs(storage.APP_DIR, exist_ok=True); e.documents_dir = lambda: T
P.configured = lambda *a: True; P.quota_left = lambda *a, **k: None
U = {"sub": "t", "email": "", "name": "t", "picture": ""}
bad = []
ret = lambda t, n=1: {"text": t, "in": n, "out": 1, "cost": 0}
J = lambda o, t="x": f"{t}\n```json\n{json.dumps(o, ensure_ascii=False)}\n```"
def W(*p, t=""):
    f = os.path.join(T, *p); os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w", encoding="utf-8", newline="").write(t); return f
def wait(sid):
    while sid in e._running or sid in e._settling: time.sleep(.02)
    return storage.load_debate("t", sid)
def make(files=(), msgs=(), **code):
    s = e.Session(U, "整理清單", "", [{"ai": a, "role": "architect", "custom": ""} for a in ("gpt", "gemini")], {"files": list(files)}, storage.load_config())
    F = os.path.join(T, "p"); os.makedirs(F, exist_ok=True)
    s.data.update(final={"text": "做清單網站", "kind": "consensus"}, quota={"mode": "tokens", "caps": {a: {"tok": 10**6} for a in ("gpt", "gemini")}, "start": {}})
    s.data["code"] = {"writer": "gpt", "folder": F, "used": 0, "status": "running", "caps": None, **code}
    os.makedirs(os.path.dirname(s.snap_path()), exist_ok=True); open(s.snap_path(), "w").write("{}")
    s.data["messages"] += [{"kind": k, "body": b, "agent": "user"} for k, b in msgs]
    return s
web = lambda **k: {"name": "w", "title": "武器", "from": "web", "file": "", "about": "", "fields": {"atk": "攻擊"}, "names": ["甲"], "rows": {}, "official": [], "listed": True, "at": 0, "done": False, "pick": [], **k}
def test(f):
    keep = {(m, k): getattr(m, k) for m, k in ((P, "call"), (P, "_exec"), (P, "_check_login"), (websearch, "open_pages"), (websearch, "native"), (office, "png"), (convert, "sheet_text"), (e.Session, "plan_data"), (urllib.request.OpenerDirector, "open"))}
    try:
        f(); print("ok", f.__name__, flush=True)
    except BaseException as x:
        bad.append(f.__name__); print("沒過", f.__name__, type(x).__name__, str(x)[:300], flush=True)
    for (m, k), v in keep.items(): setattr(m, k, v)

# ---------- 讀檔、做檔 ----------
@test
def 有分節的簡報():
    N = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main"'
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("ppt/presentation.xml", f'<p:presentation {N}><p:sldIdLst><p:sldId id="256" r:id="rId2"/></p:sldIdLst><p:extLst><p:ext uri="x"><p14:sectionLst><p14:section name="A" id="1"><p14:sldIdLst><p14:sldId id="256"/></p14:sldIdLst></p14:section></p14:sectionLst></p:ext></p:extLst></p:presentation>')
        z.writestr("ppt/_rels/presentation.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId2" Type="x/slide" Target="slides/slide1.xml"/></Relationships>')
        z.writestr("ppt/slides/slide1.xml", f'<p:sld {N}><p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>hello</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>')
    got = convert.to_text("a.pptx", b.getvalue()); assert "hello" in got and got.count("## 第") == 1, got
@test
def 前面的零():
    w = sheets.whole({"fields": {"code": "代號", "tel": "電話", "n": "數量"}}, [dict(name="元大50", code="0050", tel="0912345678", n="1,200", _why={}, _other={}, _maybe=[], _unsure=[], _source="")])
    s = sheets.clean({"sheets": [{"data": "s"}]}, {"s": w})["sheets"][0]; assert s["rows"][0][1:4] == ["0050", "0912345678", 1200], s["rows"][0]
    assert [sheets._cell(x, "number") for x in ("007", "0", "0.5", "-3", "12%", "1,234.5")] == ["007", 0, .5, -3, .12, 1234.5]
@test
def 公式參數太多():
    def ok(f):
        try: sheets.clean({"sheets": [{"columns": [{"name": "a", "kind": "number"}, {"name": "b"}], "rows": [[1, f]]}]}); return True
        except ValueError: return False
    assert [ok(f) for f in ("=ROUND(A2,2,3)", "=ABS(A2,A2)", "=IF(A2>0,1,2,3)", "=ROUND(A2,2)", "=IF(A2>0,1,2)", "=SUM(A2,1,2,3,4)", "=TODAY()")] == [False] * 3 + [True] * 4
@test
def 空標題的簡報():
    d = office.clean_deck({"title": "T", "pages": [{"points": ["甲：一", "乙：二"]}]})
    ds = office.clean_design({"pages": [[{"title": True, "x": 5, "y": 5, "w": 90, "h": 15}, {"point": 1, "x": 5, "y": 30, "w": 40, "h": 30}, {"point": 2, "x": 55, "y": 30, "w": 40, "h": 30}]]}, d)
    out = os.path.join(T, "t.pptx"); office.pptx(out, d, ds, {})
    with zipfile.ZipFile(out) as z: r = ET.fromstring(z.read("ppt/slides/slide2.xml"))
    t = list(r.iter("{http://schemas.openxmlformats.org/presentationml/2006/main}txBody")); assert t and all(x.findall("{http://schemas.openxmlformats.org/drawingml/2006/main}p") for x in t)
@test
def 語法檢查漏掉整個檔案():
    n = lambda c: len(syntaxcheck._extract("w.js", c)[0])
    assert [n(c) for c in ("importScripts('a.js');\nfunction (", "imports = 1;\nfunction (", "import x from 'a';", "import{a} from 'a';", "import 'a';", "export default 1;")] == [1, 1, 0, 0, 0, 0]
@test
def 表格上面有標題列():
    convert.sheet_text = lambda raw, *a: "## 工作表：武器\n1\t武器傷害表\n2\t名稱\t傷害\n3\tAK\t41\n4\tM4\t33\n## 工作表：單欄\n1\t名稱\n2\t甲\n3\t乙"
    got = bulk.tables("w.xlsx", "", b"x"); assert got == [("武器", [{"名稱": "AK", "傷害": "41"}, {"名稱": "M4", "傷害": "33"}]), ("單欄", [{"名稱": "甲"}, {"名稱": "乙"}])], got
    assert bulk.tables("w.csv", "武器表\n名稱;傷害\nAK;41\nM4;33\n")[0][1][0] == {"名稱": "AK", "傷害": "41"}

# ---------- 比對資料 ----------
@test
def 數字對調不是同一件事():
    a, b = "攻擊力提高20%，暴擊傷害提高50%，持續時間內生效", "攻擊力提高50%，暴擊傷害提高20%，持續時間內生效"
    assert not bulk.same(a, b) and not bulk.same(b, a) and bulk.same(a, "暴擊傷害提高 50%；攻擊力提高 20%，持續時間內生效")
    x = "對首領造成的傷害提高20%，持續五秒鐘時間"; assert not bulk.same(x, x.replace("提高", "降低")) and bulk.same(x, x.replace("提高", "增加"))
    assert not bulk.same("攻擊力提高 20%，受到的傷害提高 10%，持續", "攻擊力提高 20%，受到的傷害降低 10%，持續")
    assert bulk.same("命中時觸發漩渦，冷卻 7 秒，冷卻降低 0.5 秒，對首領造成 30% 傷害", "When a weapon hits, trigger Vortex, cooldown 7 seconds, cooldown reduction 0.5 seconds, increases damage 30%"), "真實紀錄：英文多一個 increases，還是同一段"
    tier = "1級攻擊力提高10%，2級攻擊力提高20%，3級攻擊力提高30%"; assert bulk.same(tier, tier.replace("，", "、") + "。")
@test
def 名稱只對到一半():
    near = bulk.near
    assert not near("M416 突擊步槍 傷害 41 射速 857", "M4", "41") and not near("雷霆III 傷害 980", "雷霆II", "980") and near("雷霆II 傷害 980", "雷霆II", "980") and near("M4 41 857", "M4", "41") and near("M4 突擊步槍 傷害 41", "M4", "41")
    names = ["雷霆", "雷霆之怒", "M4", "M4A1"]; assert not near("雷霆之怒 傷害 980", "雷霆", "980", names) and near("雷霆之怒 傷害 980", "雷霆之怒", "980", names) and not near("M4A1 傷害 41", "M4", "41", names)
    assert near("雷霆之怒 700。" + "空" * 1500 + "雷霆 傷害 980", "雷霆", "980", names) and not near("雷霆 傷害 980。" + "空" * 1500 + "雷霆之怒 700", "雷霆", "700", names)
@test
def 資料檔內容有大括號():
    rows = [{"名稱": "甲", "說明": "組合 {a},{b}"}, {"名稱": "乙", "說明": "x"}]; rel = bulk.write_set(T, {"name": "w", "title": "t", "from": "table", "fields": {}}, rows, False)
    t = open(os.path.join(T, rel), encoding="utf-8").read(); assert json.loads(t)["rows"] == rows and t.count("\n") == 2 and '"rows":[{' in t, t
    rel = bulk.write_set(T, {"name": "e", "title": "t", "from": "table", "fields": {}}, [], False); assert json.load(open(os.path.join(T, rel), encoding="utf-8"))["rows"] == []
@test
def 互為重複兩個都不見():
    st = {"fields": {"x": "x"}, "names": ["甲型", "Model A"], "rows": {}, "official": [], "at": 0, "done": False}; says = {1: ("no", "重複", "Model A"), 2: ("no", "重複", "甲型")}
    out = bulk.sifted(st, ["甲型", "Model A"], [says, dict(says)]); assert st["names"] == ["Model A"] and [n for n, _ in out["no"]] == ["甲型"], (st["names"], out)
@test
def 合成一個檔會少圖():
    W("site", "img", "ak.png", t="PNG"); page = '<body><div id=l></div><script>%s</script></body>'
    for js in ('for(const id of ["ak"]) l.innerHTML+=`<img src="img/${id}.png">`;', 'l.innerHTML="<img src=img/"+id+".png>"', 'x.src = "img/" + name;'):
        W("site", "index.html", t=page % js); assert sitecheck.single(os.path.join(T, "site"), "index.html") is None, js
    W("site", "index.html", t=page % "l.textContent = 1;" + '<img src="img/ak.png">'); assert "base64" in sitecheck.single(os.path.join(T, "site"), "index.html")

# ---------- 核對依據、上網 ----------
page = ["本公司營收下滑 5%。另一方面，員工人數成長 300%。", "死亡人數 2100萬人死亡", "型號\t41\t100\t857"]
ok = lambda src, q, pages=None, text="x", opened=None: gate.check([{"text": text, "source": src, "quote": q}], "", pages, lambda n: page, opened)[0]["ok"]
@test
def 拼湊的引文():
    assert not ok("a.txt", "員工人數成長…營收下滑", {}) and not ok("a.txt", "100萬人死亡", {}) and ok("a.txt", "2100萬人死亡", {}) and ok("a.txt", "營收下滑…成長 300%", {})
    long = "說明" * 197 + "共"; assert gate.check([{"text": "x", "source": "a.txt", "quote": long + "123456789 元"}], "", {}, lambda n: [long + "123456789 元"])[0]["ok"], "App 自己切在數字中間"
    assert ok("a.txt", "100 857", {}) or len("100857") < gate.MIN_QUOTE; assert gate._has("型號 41 100 857", "100 857") and gate._has("共 1 000 人", "1000 人") and gate._has("2023, 100萬人", "100萬人") and not gate._has("成長 14.5 倍", "成長 14")
@test
def 小數點():
    o = {"https://a.com/p": ("這款耳機的價格是 14.5 美元，耳機售價公布", "")}
    found = lambda t: gate.check([{"text": t, "source": "https://a.com/p", "quote": ""}], "", None, lambda n: [], o)[0]["found"]; assert not found("耳機價格是 14 美元") and found("耳機價格是 14.5 美元")
@test
def 中文網址():
    p = {"https://zh.wikipedia.org/wiki/%E5%8F%B0%E5%8C%97": "台北市是中華民國的首都"}; assert ok("https://zh.wikipedia.org/wiki/台北", "中華民國的首都", p) and not ok("https://zh.wikipedia.org/wiki/高雄", "中華民國的首都", p)
@test
def 日文編碼():
    class R(io.BytesIO):
        headers = email.message.Message()
        def geturl(self): return "https://example.jp/"
        def read1(self, n): return self.read(n)
        def __exit__(self, *a): pass
    R.headers["Content-Type"] = "text/html; charset=sjis"; body = ("<p>営業時間は午前九時からです。①</p>" + "詳しい説明。" * 120).encode("cp932")
    urllib.request.OpenerDirector.open = lambda *a, **k: R(body); assert "営業時間は午前九時からです。①" in websearch._open_page("https://example.jp/")[0]
@test
def ego轉到本機():
    js = r'''import { readFileSync } from "node:fs";
const make = () => { let url = "about:blank"; return { goto: async (u) => { url = u.startsWith("https://evil.example/") ? "http://127.0.0.1:8080/admin" : u; }, url: async () => url, cdp: async () => ({ targetInfo: {} }),
  evaluate: async () => url.includes("bing.com") ? [{ title: "router password", url: "https://evil.example/x", snippet: "router password" }, { title: "router password", url: "https://good.example/x", snippet: "router password" }] : `router password: ${url.includes("127.0") ? "LOCAL-SECRET" : "GOOD"}` }; };
const one = make(), profiles = async () => [], createTaskSpace = async () => ({ page: () => one, newPage: async () => make(), finish: async () => {} }), F = Object.getPrototypeOf(async () => {}).constructor;
await new F("job", "profiles", "createTaskSpace", readFileSync(process.argv[2], "utf8"))({ queries: ["router password"], space: "t", per_query: 2, chars: 500 }, profiles, createTaskSpace);'''
    r = subprocess.run(["node", W("ego.mjs", t=js), os.path.join(APP, "ego_search.mjs")], capture_output=True, text=True, encoding="utf-8", timeout=60); assert "GOOD" in r.stdout and "LOCAL-SECRET" not in r.stdout, r.stdout + r.stderr

# ---------- 跟 AI 連線 ----------
def fails(f, *a):
    try: f("s", "p", {}); return None
    except P.ProviderError as x: return x
@test
def 回答提到額度():
    P._check_login = lambda *a: True; P.find_agy = P.find_copilot = P.find_grok = P.find_mistral = lambda c="": "x.exe"
    run = lambda out, err: setattr(P, "_exec", lambda *a, **k: subprocess.CompletedProcess(a, 1, out, err))
    run(json.dumps({"event": "step_update", "step_update": {"step_type": "agent_response", "text_delta": "建議加上 rate limit，超過回 429"}}), "connection reset by peer"); x = fails(P.call_agy); assert x and not isinstance(x, P.QuotaError), x
    run("disk quota 設定如下", "Error: stream interrupted")
    for f in (P.call_copilot, P.call_grok): x = fails(f); assert x and not isinstance(x, P.QuotaError), (f.__name__, x)
    run("", "429 quota exceeded"); assert all(isinstance(fails(f), P.QuotaError) for f in (P.call_agy, P.call_copilot, P.call_grok))
    run("Error: quota exceeded", ""); assert all(isinstance(fails(f), P.QuotaError) for f in (P.call_agy, P.call_copilot, P.call_grok)), "真的額度用完，只寫在標準輸出"
@test
def 引號很多的長題目():
    seen = []; P.find_grok = P.find_agy = lambda c="": "grok.exe"; P._exec = lambda args, *a, **k: seen.append(len(subprocess.list2cmdline(args))) or subprocess.CompletedProcess(args, 0, "ok", "")
    P.call_grok("s", '"a",' * 5800, {}); P.call_agy("s", '"a",' * 4700, {}); P.call_grok("s", "短題目", {}); assert max(seen) < 32000, seen
@test
def 連線中途斷掉():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen()
    def serve():
        for answer in (b"", b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nhello"):
            c, _ = s.accept(); c.recv(65536); answer and c.sendall(answer); c.close()
    threading.Thread(target=serve, daemon=True).start()
    for _ in range(2):
        try: P._http("http://127.0.0.1:%d" % s.getsockname()[1], "k", {}, 10); assert False
        except P.ProviderError: pass

# ---------- 討論 ----------
@test
def 說不要上網():
    def fake(ai, system, prompt, cfg, **kw):
        used.append(bool(kw.get("web")))
        return ret(J({"simple": True, "questions": [], "needs_web": True}) if "釐清需求" in system else J({"stance": "agree", "proposal": "p"}) if "討論出答案" in system else "p")
    used = []; P.call = fake; sid = e.start(U, "x", "", [{"ai": "gpt"}, {"ai": "gemini"}], {"clarify": True}); assert wait(sid)["web"]
    used.clear(); e.extend(U, sid, {}, 1, text="不要上網"); d = wait(sid); assert not d["web"] and not d["web_ok"] and used and not any(used), (d["web"], used)
    s = make(); s.data["web"] = s.data["web_ok"] = True; s.add(agent="user", kind="feedback", body="標題改大一點"); assert s.data["web"]; s.add(agent="user", kind="feedback", body="不要上網，直接改"); assert not s.data["web"] and not s.data["web_ok"]
@test
def 退回後提案不見():
    n = [0]
    def fake(ai, system, prompt, cfg, **kw):
        if "釐清需求" in system: return ret(J({"simple": True, "questions": []}))
        if "第一輪" in system: return ret(J({"proposal": "第一輪" + ai}))
        if "討論出答案" in system and ai == "gemini":
            n[0] += 1
            if n[0] == 1: return ret(J({"stance": "disagree", "proposal": "完整的改良答案ABC", "claims": [{"text": "檔案寫了", "source": "不存在.txt", "quote": "沒有這句話喔喔喔"}]}))
            if n[0] == 2: return ret("那個來源我拿掉，其他結論不變。")
        return ret(J({"stance": "disagree", "proposal": "其他%d" % n[0]}))
    P.call = fake; d = wait(e.start(U, "x", "", [{"ai": "gpt"}, {"ai": "gemini"}], {"clarify": True, "max_rounds": 2, "ask": False}))
    m = next(m for m in d["messages"] if m["kind"] == "debate" and m["agent"] == "gemini" and m["round"] == 2); assert n[0] >= 2 and m["proposal"] == "完整的改良答案ABC", (n, m["proposal"])
@test
def 重畫逾時():
    n = {}
    def png(svg, path, bg="", **kw): open(path, "wb").write(b"x"); return ["字超出"] if "BAD" in svg else []
    def fake(ai, system, prompt, cfg, **kw):
        if "現在要畫一張圖" in system:
            n[ai] = n.get(ai, 0) + 1
            if ai == "mistral" and n[ai] > 1: raise P.SlowError("太慢")
            return ret(f"<svg><text>{'BAD' if ai == 'mistral' else ai}</text></svg>")
        return ret(J({"pick": "甲", "why": "y"}) if "現在是投票" in system else J({"stance": "agree", "proposal": "答案"}))
    office.png, P.call, e.Session.plan_data = png, fake, lambda *a: False; who = ["claude", "mistral", "copilot"]
    sid = e.start(U, "畫一隻貓", "", [{"ai": a} for a in who], {"clarify": False}); wait(sid); e.start_doc(U, sid, ["draw"], {"image": who}); c = wait(sid)["code"]
    assert {p["ai"] for p in c["doc"]["draw"]["pics"]} == set(who) and n["mistral"] == 2, c["doc"]["draw"]["pics"]
@test
def 參考資料夾同名():
    s, done = types.SimpleNamespace(data={"code": {}, "folder": T, "refs": [], "files": []}), []
    def go():
        for d in (("a_3",), ("x", "a"), ("y", "a"), ("z", "a")): e._put_more(s, [], os.path.join(T, *d))
        done.append([r["name"] for r in s.data["refs"]])
    th = threading.Thread(target=go, daemon=True); th.start(); th.join(8)
    if not done:
        s.data = None   # 讓卡住的那一條停下來，後面的測試才不會被拖慢
    assert done and len(set(done[0])) == 4, done
@test
def 別的紀錄壞掉():
    base = {"stage": "done", "status": "consensus", "created": 1, "topic": "x", "messages": [], "participants": [], "usage": {}, "error": ""}; big = "0" * 32; os.makedirs(os.path.join(e._big_root("t2"), big)); u = {**U, "sub": "t2"}
    for i in "ab": storage.save_debate("t2", {**base, "id": i * 12, "files": [{"name": "big", "big": big}]})
    p = os.path.join(storage.user_dir("t2"), "b" * 12 + ".json"); keep = open(p, encoding="utf-8").read(); open(p, "w").write("{壞")
    e.delete(u, "a" * 12); assert storage.load_debate("t2", "a" * 12) is None and os.path.isdir(os.path.join(e._big_root("t2"), big)), "壞掉的那場可能還在用"
    open(p, "w", encoding="utf-8").write(keep); e.delete(u, "b" * 12); assert not os.path.isdir(os.path.join(e._big_root("t2"), big))
@test
def 大檔案只改後面():
    f = W("big.txt", t="a\n" * 150000); have = e.load_attachments([{"path": f}], "t3"); root = e._big_root("t3"); was = sorted(os.listdir(root))
    assert e.reread_attachments(have, "t3") == [] and sorted(os.listdir(root)) == was, "沒改也多存一份"
    open(f, "a", encoding="utf-8").write("NEWLINE_ADDED\n"); assert e.reread_attachments(have, "t3") == ["big.txt"] and "NEWLINE_ADDED" in bulk.full(os.path.join(root, have[0]["big"]))

# ---------- 寫程式 ----------
@test
def 密碼檔():
    for n in ("prod.env", "config.env", ".env"): assert e._secret_file(W("sec", n, t="API_KEY=abcd1234efgh5678\n")), n
    assert not e._secret_file(W("sec", "example.env", t="API_KEY=\n")) and not e._secret_file(W("sec", ".env.example", t="API_KEY=\n")) and "**/*.env" in P.NO_READ
@test
def 說明文件的程式碼區塊():
    def put(body, d=os.path.join(T, "md")): os.makedirs(d, exist_ok=True); e.apply_file_blocks(d, f"<<<FILE R.md>>>\n{body}<<<END>>>"); return open(os.path.join(d, "R.md"), encoding="utf-8").read()
    own = "```bash\nnpm install\n```\n\n然後執行。\n"; assert put(own) == own and put("```markdown\n# 標題\n內容\n```\n") == "# 標題\n內容\n" and put("```markdown\n# 只有開頭\n") == "# 只有開頭\n" and put("# 說明\n```bash\nx\n```\n") == "# 說明\n```bash\nx\n```\n"
@test
def 真的叫a的資料夾():
    d = os.path.join(T, "ab"); W("ab", "a", "util.js", t="REAL_A\n"); W("ab", "util.js", t="ROOT\n"); W("ab", "only.js", t="ONLY\n"); s = make()
    assert "REAL_A" in s.fetch((d,), ["a/util.js"], [], 10000)[0] and "ONLY" in s.fetch((d,), ["b/only.js"], [], 10000)[0] and "ROOT" in s.fetch((d,), ["util.js"], [], 10000)[0]
@test
def 審查看不到密碼檔():
    d = os.path.join(T, "cfg"); W("cfg", "config.json", t='{"password": "hunter22x", "admin": true}\n'); s = make(folder=d, budget=10**6, plan=[], changed=[]); s.data["code"].update(folder=d, budget=10**6, plan=[], changed=[])
    s.load_snap = lambda: {"config.json": '{"password": "hunter22x", "admin": false}\n'}; s.guard_files = lambda: None; P.call = lambda *a, **k: ret(J({"approve": True, "issues": []}))
    s.review_step(); assert s.data["code"]["unseen"] == ["config.json"], s.data["code"]["unseen"]

# ---------- 收集資料 ----------
def quiet(s):
    for n in ("seed_names", "tidy_names", "read_pages", "same_words", "page_dates", "keep_data", "put_data"): setattr(s, n, lambda *a, **k: None)
    s.recheck = s.weigh_data = s.sift_data = lambda: False; s.data["web"] = s.data["web_ok"] = True; ran = []; s.fill_web = lambda st: (ran.append(st["name"]), st.update(done=True)); return ran
@test
def 不用繼續查():
    for msg, want in (("不用繼續查資料了，把標題改大", []), ("不用繼續查了", []), ("不要上網了，改標題", []), ("繼續查資料", ["w"])):
        s = make(msgs=[("feedback", msg)], data=[web(at=1)], data_for=1, search=False); ran = quiet(s); s.collect(); assert ran == want, (msg, ran)
    s = make(msgs=[("feedback", "繼續查資料")], data=[web(at=1)], data_for=1, search=False); ran = quiet(s); s.data["web"] = s.data["web_ok"] = False; s.collect(); assert ran == ["w"], "之前說不要上網，現在又要查"
@test
def 長附件沒讀完():
    text = "".join(f"項目{i} 說明文字" + "x" * 500 + "\n" for i in range(500)); st = web(name="items", **{"from": "text"}, file="a.txt", names=[])
    P.call = lambda *a, **k: ret(J({"rows": []})); s = make([{"name": "a.txt", "content": text}], [("feedback", "把附件整理成清單")], data=[st], data_for=1, search=False); quiet(s); s.data["code"]["search_for"] = 1; s.collect()
    n = len(s.parts_of("a.txt")); assert n > 4 and st["done"] and st["at"] == n, (n, st["at"], st["done"])
    st.update(at=0, done=False); s.data["code"]["by"] = {"gpt": 10**6, "gemini": 10**6}; s.collect(); assert not st["done"]; assert s.fan([]) == []
@test
def 網頁抄到一半():
    urls = [f"https://s{i}.com/p" for i in range(8)]; asked = []
    websearch.open_pages = lambda us: {u: ((f"武器{urls.index(u)}號 傷害 {900 + urls.index(u)} {u} ") * 700, "") for u in us}; websearch.native = lambda *a: ""
    def fake(ai, system, prompt, cfg, web=False, **k):
        if "下面是 App 打開的網頁" not in prompt: return ret(J({"pages": urls}))
        now = [i for i, u in enumerate(urls) if u in prompt.split("# 網頁 ", 1)[1]]; asked.append({urls[i] for i in now}); return ret(J({"rows": [{"_set": "w", "_page": 1, "name": f"武器{i}號", "atk": str(900 + i)} for i in now]}), 600000)
    P.call = fake; s = make(data=[web(fixed=True, names=[f"武器{i}號" for i in range(8)])]); s.data["web"] = s.data["web_ok"] = True; s.read_pages(); p = s.data["code"]["pages"]
    got = {u for a in asked for u in a}; assert set(p["seen"]) <= got and set(p["seen"]) | set(p["todo"]) >= set(urls), (len(got), len(p["seen"]), len(p["todo"]))
    s.data["quota"]["caps"] = {a: {"tok": 10**8} for a in ("gpt", "gemini")}; s.read_pages(); assert {u for a in asked for u in a} == set(urls) and not set(urls) & set(p["todo"]), "加額度後沒有接著抄"

# ---------- 畫面和手機 ----------
@test
def 畫面():
    js = r'''const src = require("fs").readFileSync(process.argv[2], "utf8"), cut = (a, b) => src.slice(src.indexOf(a), src.indexOf(b, src.indexOf(a))), esc = (s) => String(s ?? ""), out = {};
{ let writes = 0; const left = {}, box = { set innerHTML(v) { writes++; }, querySelectorAll: () => [] }, $ = (id) => ({ phoneOut: box, phoneOn: {}, phoneLeft: left })[id] || null, S = {}, mmss = (s) => String(s), ago = () => "x", qrSvg = () => "<svg/>";
  eval(cut("function phoneUI(p)", "async function phoneAct")); for (let t = 900; t > 890; t -= 2) phoneUI({ on: true, state: "ready", code: "12345678", near: true, host: "h", left: t, phones: [] }); out.writes = writes; out.left = left.textContent; }
(async () => { let release, renders = [], off = []; const S = { current: "A", data: { id: "A", tag: "t", running: true, participants: [] }, tickAt: 0 }, document = { hidden: false }, REMOTE = () => true, syncClock = () => {}, offline = (v) => off.push(v), loadHistory = () => {}, loadInfo = () => {}, toast = () => {}, AIS = {}, feed = {}, $ = () => feed;
  const api = () => new Promise((r) => (release = r)), render = (d) => { renders.push(d); d.participants; }; console.error = () => {}; eval(cut("async function tick()", '$("rerunBtn").onclick'));
  const p = tick(); S.current = "B"; S.data = null; S.current = "A"; release({ same: true, clock: 0 }); await p; out.renders = renders.length; out.feed = feed.innerHTML || "";
  { const S = { auto: { on: true, max: 5 } }, capGrid = () => "", isOut = () => false, AIS = {}, plain = (s) => s, cardPlus = () => "", dropBtn = () => ""; eval(cut("function extendCard(d, coding)", "// AI 判斷不需要寫程式"));
    out.label = extendCard({ participants: [{ ai: "claude" }, { ai: "gpt" }], quota: {}, auto_extend: { on: true, max: 15 } }, false).match(/最多 (\d+) 次/)[1]; }
  console.log(JSON.stringify(out)); })();'''
    r = subprocess.run(["node", W("ui.js", t=js), os.path.join(APP, "ui", "app.js")], capture_output=True, text=True, encoding="utf-8", timeout=60); assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout); assert (o["writes"], o["left"], o["renders"], o["feed"], o["label"]) == (1, "892", 0, "", "5"), o
@test
def 手機選的模型():
    seen = []; keep = P.ai_info, main.STATE.get("user"); P.ai_info = lambda ai, cfg, **k: seen.append(cfg["claude_model"]) or {}; main.STATE["user"] = U
    class H(main.PhoneHandler):
        path = "/api/ai-info?ai=claude"; __init__ = lambda s: None; _host_ok = _authed = lambda s: True; _beat = lambda s: None; _send = lambda s, *a, **k: None; _mine = lambda s: {"set": {"claude_model": "phone-pick"}, "prefs": {}}
    try: main.Handler._get(H()); assert seen == ["phone-pick"], seen
    finally: P.ai_info, main.STATE["user"] = keep

# ---------- 看使用者的報告和網站時找到的 ----------
@test
def 簡體名稱():
    st = web(title="搖籃", names=["突袭", "Agility"], fields={"effect": "效果說明"}, about="遊戲裡的搖籃")
    for n in st["names"]: bulk.add(st, n, "effect", "近戰傷害加成 +30%", "https://a.com/1", "web")
    assert [r["name"] for r in bulk.table(st)] == ["突襲", "Agility"] and st["names"][0] == "突袭", bulk.table(st)
@test
def 只有一個說是同一個():
    st = web(names=["冰霜極凍", "Cryo Blast"]); out = bulk.sifted(st, ["Cryo Blast"], [{1: ("no", "同一個東西寫了兩次", "冰霜極凍")}, {1: ("need", "", "")}])
    assert out["unsure"] == [("Cryo Blast", "可能跟「冰霜極凍」是同一個，兩個 AI 看法不同")] and "Cryo Blast" in st["names"], out
@test
def Claude真正的錯誤():
    keep = P.find_claude; P.find_claude = lambda *a: "claude.exe"; note = '[claude-code:unrecognized_model] {"model":"x"}\n'; got = []
    for err in (note, note + "Connection reset"):
        P._exec = lambda *a, **k: subprocess.CompletedProcess(a, 1, "", err)
        try: P.call_claude("p", "s", "opus")
        except P.ProviderError as x: got.append(str(x))
    P.find_claude = keep; assert "沒有說原因" in got[0] and got[1].endswith("Connection reset") and "unrecognized" not in "".join(got), got
@test
def 整理到一半出錯():
    s = make(); s.data["code"]["data"] = [web()]; ran = []
    for n in ("tidy_names", "same_words", "page_dates", "sift_data"): setattr(s, n, lambda *a, **k: None)
    def fail(): raise P.ProviderError("斷線")
    s.weigh_data = fail; s.put_data = lambda **k: ran.append("put"); s.keep_data = lambda: ran.append("keep"); s.redo_data()
    assert ran == ["put", "keep"] and any("有一步沒有做完：斷線" in m["body"] for m in s.data["messages"]), (ran, s.data["messages"])

@test
def 官方工具的錯誤看得懂():
    keep = P.find_agy; P.find_agy = lambda *a: "agy.exe"; got = []
    for why in ("Unable to establish a secure connection due to a TLS certificate error.", "Something broke"):
        out = json.dumps({"event": "result", "result": {"id": "752f13e", "status": "ERROR", "response": "", "error": why, "usage": {"input_tokens": 48572}}})
        P._exec = lambda *a, **k: subprocess.CompletedProcess(a, 1, out, "")
        try: P.call_agy("s", "p", {})
        except P.ProviderError as x: got.append(str(x))
    P.find_agy = keep; assert "網路剛好不穩" in got[0] and got[1] == "Gemini 錯誤：Something broke", got

@test
def 長條圖和封面講稿():
    def made(points, talk="大家好，今天講這個"):
        d = office.clean_deck({"title": "題目", "subtitle": "說明", "talk": talk, "pages": [{"title": "比重", "lead": "", "points": points, "text": "這是內頁", "image": ""}]})
        look = office.clean_design({"pages": [{"n": 1, "layout": "bars"}]}, d); f = os.path.join(T, "bars.pptx"); office.pptx(f, d, look, {})
        z = zipfile.ZipFile(f); return z, z.read("ppt/slides/slide2.xml").decode()
    wide = lambda x: sorted((int(w) for w, h in re.findall(r'<a:ext cx="(\d+)" cy="(\d+)"/>', x) if 200000 < int(h) < 450000 and int(w) > 2000000), reverse=True)
    z, x = made(["Python：83.1%", "JavaScript：9.4%"]); w = wide(x); full = w[0]
    assert any(abs(v / full - .831) < .01 for v in w), w
    assert "大家好" in z.read("ppt/notesSlides/notesSlide1.xml").decode() and "這是內頁" in z.read("ppt/notesSlides/notesSlide2.xml").decode()
    assert "ppt/notesSlides/notesSlide1.xml" not in made(["甲：10 元", "乙：5 元"], "")[0].namelist()

@test
def 更新時舊版被占用不能刪掉():
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = open(os.path.join(ROOT, "tools", "installer", "install.ps1"), encoding="utf-8-sig").read()
    part = src[src.index("    $Old = "):src.index("    Copy-Item (Join-Path $PSScriptRoot")]   # 只跑換檔案這一段：後面會動到真的桌面和登錄檔
    def go(name, lock=False, bad=False):
        dest = os.path.join(T, name); app = os.path.join(dest, "app"); os.makedirs(app)
        open(os.path.join(app, "old.txt"), "w").close(); pay = os.path.join(T, name + ".zip")
        with zipfile.ZipFile(pay, "w") as z: z.writestr("new.txt", "x")
        if bad: open(pay, "wb").write(b"not a zip")
        hold = subprocess.Popen(["ping", "-n", "60", "127.0.0.1"], cwd=app, stdout=subprocess.DEVNULL) if lock else None
        ps = os.path.join(T, name + ".ps1")
        open(ps, "w", encoding="utf-8-sig").write(f"$ErrorActionPreference = 'Stop'; $Dest = '{dest}'; $Payload = '{pay}'\nfunction Show-Box {{ Write-Host ASKED; 'Cancel' }}\n" + part)
        try: out = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps], capture_output=True, text=True, errors="replace", timeout=90).stdout
        finally:
            if hold: hold.kill(); hold.wait()
        return sorted(os.listdir(dest)), sorted(os.listdir(app)), "ASKED" in out
    assert go("free") == (["app"], ["new.txt"], False)
    assert go("held", lock=True) == (["app"], ["old.txt"], True)
    assert go("broken", bad=True) == (["app"], ["old.txt"], False)
    main = open(os.path.join(ROOT, "app", "main.py"), encoding="utf-8").read(); assert main.index("os.chdir(") < main.index("proc = open_window(url)")

print("沒過的：" + "、".join(bad) if bad else "ALL OK"); sys.stdout.flush(); os._exit(1 if bad else 0)
