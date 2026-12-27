"""全功能測試：討論、程式、HTML、表格資料、上網查資料、PPT、Word、Excel、製圖，從按下開始跑到做出成品，再打開成品檢查。
平常（run.ps1、打包）用假的 AI，不花額度。用真的 AI：py tests\\all_test.py --real [項目…] [--ai=claude,gpt] [--calls=60]
成品和報告放在 ..\\AI討論-測試結果\\時間；不碰使用者的紀錄和設定。"""
import ast, json, os, re, struct, subprocess, sys, tempfile, threading, time, zipfile, zlib
from concurrent.futures import ThreadPoolExecutor
from xml.etree import ElementTree as ET
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARGS = sys.argv[1:]; REAL = "--real" in ARGS; opt = lambda k, v: next((a.split("=", 1)[1] for a in ARGS if a.startswith(f"--{k}=")), v)
OUT = os.path.join(os.path.dirname(ROOT), "AI討論-測試結果", time.strftime("%Y%m%d-%H%M%S")) if REAL else tempfile.mkdtemp()
os.makedirs(OUT, exist_ok=True); was = os.environ["APPDATA"]; os.environ["APPDATA"] = os.path.join(OUT, "App資料"); sys.path.insert(0, os.path.join(ROOT, "app"))
import convert, engine as e, office, providers, sitecheck, storage, websearch
assert storage.APP_DIR.startswith(OUT)
if REAL: os.environ["APPDATA"] = was   # AI 的官方工具要用原本的登入
AIS = opt("ai", "claude,gpt").split(","); MOST = int(opt("calls", "60")); LIMIT = 1200 if REAL else 60
e.documents_dir = lambda: os.path.join(OUT, "文件")
U = {"sub": "all", "email": "", "name": "t", "picture": ""}; P = [{"ai": a} for a in AIS]; used, lock = {}, threading.Lock(); count, planet = [0], [0]   # 全部叫了幾次 AI、上網查資料那一項幾次
FACTS = "社區圖書館 2025 年：借書 1280 本，其中童書佔 73%。六月辦了 4 場說故事活動，每場大約 25 人。讀者最希望晚上開到九點。預算：買書 30000 元、活動 12000 元、設備 8000 元。"


# ---------- 開始、等它做完 ----------
def wait(i):
    end = time.time() + LIMIT
    while i in e._running or i in e._settling:
        if time.time() > end:
            e.stop(i); time.sleep(5); raise AssertionError(f"超過 {LIMIT} 秒還沒做完")
        time.sleep(.05)
    d = storage.load_debate("all", i)
    if REAL:
        with open(os.path.join(OUT, f"紀錄_{i}.json"), "w", encoding="utf-8", errors="replace") as f: json.dump(d, f, ensure_ascii=False, indent=1)
    assert not d["error"], d["error"]
    return d
def go(topic, folder="", files=(), **o):
    caps = {} if REAL else {"quota_mode": "tokens", "token_budget": 900000}
    return e.start(U, topic, folder, P, {"clarify": False, "files": [{"name": n, "content": t} for n, t in files], **caps, **o})
def new(name): p = os.path.join(OUT, name); os.makedirs(p, exist_ok=True); return p
def code(topic, folder, writer=0, **o): return go(topic, folder, direct={"kind": "code", "writer": AIS[writer], "rounds": 3 if REAL else 1}, **o)   # Claude 直接改檔案、別的 AI 交出檔案內容：兩種都要測到
def doc(topic, kind, pages=None, **o): return wait(go(topic, direct={"kind": "doc", "kinds": [kind], "roles": {}, "rounds": 2 if REAL else 1, "pages": {kind: pages} if pages else {}}, files=[("資料.txt", FACTS)], **o))
def made(d, ext): return next((os.path.join(d["code"]["folder"], n) for n in d["code"]["doc"]["files"] if n.endswith(ext)), "")
def done(d): assert d["code"]["status"] in ("approved", "fixed", "solo", "drawn"), f"沒有做完：{d['code']['status']} {d.get('limit_reason') or ''}"


# ---------- 檢查成品 ----------
def run_code(path, test):
    """AI 寫的程式先看過：只有單純的計算才執行。"""
    src = open(path, encoding="utf-8").read(); tree = ast.parse(src)
    for n in ast.walk(tree):
        if isinstance(n, ast.Import): bad = [a.name for a in n.names if a.name not in ("math", "statistics", "typing")]
        elif isinstance(n, ast.ImportFrom): bad = [n.module] if n.module not in ("math", "statistics", "typing", "collections.abc", "__future__") else []
        elif isinstance(n, ast.Name): bad = [n.id] if n.id in ("open", "exec", "eval", "compile", "input", "globals", "getattr", "breakpoint") or n.id.startswith("__") and n.id != "__name__" else []
        else: bad = [n.attr] if isinstance(n, ast.Attribute) and n.attr.startswith("__") else []
        assert not bad, f"程式用了不需要的東西，沒有執行：{bad}"
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", "-c", src + "\n" + test], capture_output=True, text=True, encoding="utf-8", timeout=20, cwd=OUT)
    assert r.returncode == 0, "程式算錯或不能執行：" + r.stderr[-300:]
def browse(folder, script):
    """網站沒有錯誤；再真的操作一次，回傳 script 算出的文字。不能連網路。"""
    todo, why = sitecheck.pages(folder, [f for f in os.listdir(folder) if f.endswith(".html")]); assert todo, why or "沒有做出網頁"
    shots = tempfile.mkdtemp(); bad, _, missed, _ = sitecheck.check(folder, todo, shots); assert not bad and not missed, f"網頁有錯：{bad or missed}"
    page = os.path.join(folder, "_test.html"); html = open(os.path.join(folder, "index.html"), encoding="utf-8").read()
    with open(page, "w", encoding="utf-8") as f: f.write(html + f"<script>addEventListener('load',()=>setTimeout(()=>{{let r;try{{r=(()=>{{{script}}})()}}catch(x){{r='錯誤 '+x}}document.body.innerHTML='';document.body.textContent='GOT['+r+']GOT'}},400))</script>")
    try:
        r = subprocess.run([office.find_browser("chrome") or office.find_browser("edge"), "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--host-resolver-rules=MAP * ~NOTFOUND", f"--user-data-dir={tempfile.mkdtemp()}", "--virtual-time-budget=4000", "--dump-dom", "file:///" + page.replace("\\", "/")], capture_output=True, timeout=60, stdin=subprocess.DEVNULL)
    finally: os.remove(page)
    m = re.search(r"GOT\[(.*?)\]GOT", r.stdout.decode("utf-8", "replace"), re.S); assert m, "網頁沒有回應"; return m[1]
def xml(path):
    """Office 檔：每一份 XML 都要讀得懂，提到的圖都要在 → {名稱: 樹}。"""
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None, "檔案壞了"; names = set(z.namelist()); out = {n: ET.fromstring(z.read(n)) for n in names if n.endswith((".xml", ".rels"))}
    for n, t in out.items():
        if n.endswith(".rels"):
            base = os.path.dirname(os.path.dirname(n))
            for r in t:
                if r.get("TargetMode") != "External":
                    p = r.get("Target"); p = p.lstrip("/") if p.startswith("/") else os.path.normpath(os.path.join(base, p)).replace("\\", "/"); assert p in names, f"{n} 指到不存在的 {p}"
    return out
def words(t): return "".join(x.text or "" for x in t.iter() if x.tag.endswith("}t"))
def no_junk(text):
    bad = re.findall(r"待補(?!充的)|待提供|undefined|\bNaN\b|\[object|lorem ipsum|```|<<<", text, re.I); assert not bad, f"成品裡有沒填好的字：{bad[:5]}"
def facts(text, want):
    text = text.replace(",", "").replace("，", "").replace(" ", ""); lost = [w for w in want if w not in text]; assert not lost, f"附加檔裡的數字沒有寫進去：{lost}"
def check_ppt(path, pages):
    x = xml(path); slides = [x[f"ppt/slides/slide{i}.xml"] for i in range(1, 99) if f"ppt/slides/slide{i}.xml" in x]; texts = [words(s) for s in slides]
    assert len(slides) == pages, f"要 {pages} 張，做了 {len(slides)} 張"; assert all(len(t) > 1 for t in texts), "有空白的投影片"; assert len(set(texts)) == pages, "有兩張一模一樣"
    no_junk("".join(texts)); facts("".join(texts) + "".join(words(t) for n, t in x.items() if "notesSlide" in n), ("1280", "73"))
def check_word(path, least):
    x = xml(path)["word/document.xml"]; t = words(x); tags = {y.tag.rpartition("}")[2] for y in x.iter()}; assert not re.search("(?:見|如)[下上附]?圖", t) or "drawing" in tags, "寫了「見下圖」卻沒有圖"; assert not re.search("(?:見|如)[下上附]?表", t) or "tbl" in tags, "寫了「見下表」卻沒有表"; assert len(t) >= least, f"只有 {len(t)} 個字"; no_junk(t); facts(t, ("1280", "73"))
def check_excel(path):
    x = xml(path); cells = [c for n, t in x.items() if n.startswith("xl/worksheets/sheet") for c in t.iter() if c.tag.endswith("}c")]
    fs = [f.text for c in cells for f in c if f.tag.endswith("}f")]; assert fs, "合計沒有用公式"
    text = convert.to_text("x.xlsx", open(path, "rb").read()); no_junk(text); assert "#REF" not in text; facts(text, ("30000", "12000", "8000"))
def check_png(path):
    raw = open(path, "rb").read(); assert raw[:8] == b"\x89PNG\r\n\x1a\n", "不是 PNG"; w, h = struct.unpack(">II", raw[16:24]); assert w >= 1000 and h >= 300, f"圖太小 {w}×{h}"
    i, data = 8, b""
    while i < len(raw):
        n = struct.unpack(">I", raw[i:i + 4])[0]; data += raw[i + 8:i + 8 + n] if raw[i + 4:i + 8] == b"IDAT" else b""; i += n + 12
    px = zlib.decompress(data); row = len(px) // h; assert len({px[k * row:(k + 1) * row] for k in range(h)}) > 20, "圖幾乎是空白的"
def app_data(folder, need):
    out = [json.loads(open(os.path.join(folder, "app-data", n), encoding="utf-8").read().split('"] = ', 1)[1].rstrip().rstrip(";")) for n in (os.listdir(os.path.join(folder, "app-data")) if os.path.isdir(os.path.join(folder, "app-data")) else []) if n.endswith(".js")]
    rows = [r for x in out for r in x["rows"]]; assert len(rows) >= need, f"要至少 {need} 筆，只有 {len(rows)} 筆"; return rows


# ---------- 每一項 ----------
def talk():
    d = wait(go("2 的 10 次方，減 24，再除以 10，等於多少？只要答案和一句說明。", max_rounds=2)); t = (d["final"] or {}).get("text") or ""
    assert d["stage"] == "done" and re.search(r"(?<!\d)100(?!\d)", t), f"最後答案不對：{t[:200]}"; assert {m["agent"] for m in d["messages"]} >= set(AIS), "有 AI 沒有說話"; no_junk(t)
def program():
    f = new("程式"); keep = os.path.join(f, "我的筆記.txt"); open(keep, "w", encoding="utf-8").write("不要動")
    i = code("新增 stats.py，裡面寫 median(nums)：回傳中位數，偶數個取中間兩個的平均，空清單回傳 None，不可以改到傳進來的清單。不要做別的。", f); done(wait(i))
    t = "a=[3,1,2]\nassert median(a)==2 and a==[3,1,2] and median([4,1,3,2])==2.5 and median([]) is None\n"; run_code(os.path.join(f, "stats.py"), t)
    e.feedback(U, i, "再加一個 spread(nums)：回傳最大減最小，空清單回傳 None。median 不要改。"); done(wait(i)); run_code(os.path.join(f, "stats.py"), t + "assert spread([5,1,9])==8 and spread([]) is None")
    assert open(keep, encoding="utf-8").read() == "不要動", "改到使用者的檔案"
    e.revert(U, i); assert os.path.exists(keep) and not os.path.exists(os.path.join(f, "stats.py")), "還原沒有還原乾淨"
def html():
    f = new("HTML"); done(wait(code('做一個 index.html 加法網頁：兩個數字輸入框 id="a" 和 id="b"，按鈕 id="add"，按下後把答案寫在 id="out"（只寫數字）。輸入不是數字時 out 顯示「請輸入數字」。只要一個檔案，不用外部資源。', f, -1)))
    got = browse(f, "const $=i=>document.getElementById(i),go=(a,b)=>{$('a').value=a;$('b').value=b;$('add').click();return $('out').textContent.trim()};return go('2','40')+'|'+go('0.5','-1')+'|'+go('','')"); assert got == "42|-0.5|請輸入數字", f"按下去的結果不對：{got}"
def table():
    f = new("表格資料"); csv = "品名,價格\n" + "\n".join(f"商品{k},{k * 7}" for k in range(1, 61)); done(wait(code("把附加的商品表做成 index.html，可以搜尋，60 筆都要查得到。", f, files=[("商品.csv", csv)])))
    rows = app_data(f, 60); assert {(r["品名"], r["價格"]) for r in rows} == {(f"商品{k}", str(k * 7)) for k in range(1, 61)}, "資料和附加的表格不一樣"; browse(f, "return 1")
def web():
    f = new("上網查資料"); d = wait(code("做一個太陽系八大行星的圖鑑網頁 index.html。八顆行星的直徑和衛星數量都要上網查證，並列出來源。", f, web=True)); done(d)
    rows = app_data(f, 6); no = [r["name"] for r in rows if not str(r.get("_source")).startswith("http")]; assert not no, f"沒有來源：{no}"; assert any(re.search("地球|Earth", r["name"]) for r in rows), "少了地球"; full = sum(v != "" for r in rows for k, v in r.items() if k != "name" and k[0] != "_"); assert full >= len(rows), f"{len(rows)} 筆只放進 {full} 格"; assert len(d["code"]["pages"]["seen"]) <= 60 and count[0] <= MOST, "讀太多網頁"
    if not REAL: assert len(d["code"]["pages"]["seen"]) <= 10 and not any(r["_unsure"] or r["_maybe"] for r in rows), (len(d["code"]["pages"]["seen"]), rows[0]); assert planet[0] <= 12, f"叫了 {planet[0]} 次 AI"; assert [r["name"] for r in rows] == PLANETS   # 都查到了就要停；英文網頁上的 Jupiter 就是木星
    empty = [r["name"] for r in rows if len(r.get("_unsure") or []) and all(r.get(k) == "" for k in r["_unsure"]) and not [v for k, v in r.items() if k != "name" and k[0] != "_" and v]]; assert not empty, f"只有名稱沒有內容：{empty}"; browse(f, "return 1")
def ppt(): d = doc("用附加的資料做一份圖書館年度回顧簡報。", "pptx", 5); done(d); check_ppt(made(d, ".pptx"), 5); catches("要 6 張", check_ppt, made(d, ".pptx"), 6)
def word(): d = doc("用附加的資料寫一份圖書館年度報告。", "docx", 1); done(d); check_word(made(d, ".docx"), 300 if REAL else 20)
def excel(): d = doc("用附加的資料做一張預算表，最後一列用公式算合計。", "xlsx"); done(d); check_excel(made(d, ".xlsx"))
def draw():
    i = go("畫一張圖書館說故事活動的海報", max_rounds=1, clarify=True, draw_caps={} if REAL else {a: {"tok": 900000} for a in AIS}); d = wait(i)
    if d["stage"] == "awaiting_user": e.answer(U, i, [(q["options"] or ["請自由發揮"])[0] for q in d["questions"]]); d = wait(i)   # AI 有問題要問：都選第一個
    while d["stage"] == "awaiting_user": e.answer(U, i, [], skip=True); d = wait(i)   # 還要追問：請 AI 自己決定
    c = d.get("code") or {}
    assert (c.get("doc") or {}).get("draw"), "沒有開始畫圖"; assert c["status"] in ("drawn", "tie"), c["status"]; pics = c["doc"]["draw"]["pics"]; assert len(pics) == len(AIS), f"{len(AIS)} 個 AI 只畫出 {len(pics)} 張"
    for p in pics: check_png(os.path.join(c["folder"], p["name"]))
ITEMS = {"討論": talk, "程式": program, "HTML": html, "表格資料": table, "上網查資料": web, "PPT": ppt, "Word": word, "Excel": excel, "製圖": draw}


# ---------- 假的 AI ----------
J = lambda o, say="好": f"{say}\n```json\n{json.dumps(o, ensure_ascii=False)}\n```"; FILE = lambda n, t: f"<<<FILE {n}>>>\n{t}\n<<<END>>>\n好"
PLANETS = "水星 金星 地球 火星 木星 土星 天王星 海王星".split(); ENGLISH = "Mercury Venus Earth Mars Jupiter Saturn Uranus Neptune".split(); SITE, SITE2 = "https://planets.example.org/", "https://facts.example.com/"
MEDIAN = "def median(nums):\n    s = sorted(nums)\n    n = len(s)\n    return None if not n else s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2\n"
ADD = '<!DOCTYPE html><html><head><meta charset="utf-8"><title>加法</title></head><body><h1>兩個數字相加</h1><input id="a"><input id="b"><button id="add">相加</button><p id="out">還沒算</p><script>const $=i=>document.getElementById(i);$("add").onclick=()=>{const x=$("a").value.trim(),y=$("b").value.trim();$("out").textContent=x&&y&&!isNaN(x)&&!isNaN(y)?+x+ +y:"請輸入數字"}</script></body></html>'
LIST = '<!DOCTYPE html><html><head><meta charset="utf-8"><title>清單</title></head><body><h1>資料清單</h1><ul id="l"></ul><script src="app-data/%s.js"></script><script>for(const r of window.APP_DATA["%s"].rows){const i=document.createElement("li");i.textContent=r["name"]||r["品名"];document.getElementById("l").append(i)}</script></body></html>'
SVG = lambda n: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 900"><rect width="1200" height="900" fill="#223344"/>' + "".join(f'<circle cx="{150 * k}" cy="{100 * k}" r="{40 + n}" fill="#ffcc00"/>' for k in range(1, 8)) + '<text x="300" y="820" font-size="60" fill="#fff">說故事時間</text></svg>'
def fake(ai, system, prompt, cfg, **k):
    all_, has = system + prompt, lambda *w: any(x in system for x in w); title = "行星" if "八大行星的圖鑑" in all_ else "商品" if "商品表" in all_ else ""
    if "要先準備哪些資料" in system: t = J({"site": True, "official": [], "sets": [{"name": "planets", "title": "行星", "from": "web", "file": "", "fields": [["size", "直徑"], ["moons", "衛星"], ["source_url", "來源網址"]], "names": [[n, w] for n, w in zip(PLANETS, ENGLISH)]}] if title == "行星" else [{"name": "goods", "title": "商品", "from": "table", "file": "商品.csv", "fields": []}]})
    elif "一頁就寫了很多筆" in prompt: t = J({"pages": [SITE, SITE2]})
    elif "上網找出名稱" in prompt: t = J({"names": PLANETS, "done": True})
    elif "下面是 App 打開的網頁" in prompt: t = J({"rows": [{"_set": "planets", "_page": int(p), "name": n, "_as": ENGLISH[i] if "Planet facts" in x else n, "size": f"{5000 + i} kilometers" if "Planet facts" in x else f"5,{i:03}", "moons": f"{i + 10} known moons" if "Planet facts" in x else f"{i + 10}"} for p, x in re.findall(r"(?s)# 網頁 (\d+)\n(.*?)(?=# 網頁|\Z)", prompt) for i, n in enumerate(PLANETS)]})
    elif "收集和核對資料" in system: t = J({"rows": []})
    elif "實際修改" in system: t = FILE("index.html", LIST % (("planets",) * 2 if title == "行星" else ("goods",) * 2)) if title else FILE("index.html", ADD) if "加法網頁" in all_ else FILE("stats.py", MEDIAN + ("\ndef spread(nums):\n    return max(nums) - min(nums) if nums else None\n" if "spread" in all_ else ""))
    elif has("你負責畫。"): t = FILE("圖1.svg", SVG(len(ai))) if "<<<FILE" in system else SVG(len(ai))
    elif has("現在是投票"): t = J({"pick": re.search(r"## (.)", prompt.split("# 要比的圖")[1])[1], "why": "清楚"})
    elif has("你負責文案"): t = J({"title": "圖書館回顧", "subtitle": "2025", "plan": [f"重點{n}" for n in range(1, 5)] if "簡報（PPT）" in system else ["全年"], "pages": [{"n": n, "title": f"重點{n}", "lead": "", "points": ["借書：1280 本", f"童書：73%，第 {n} 點"], "text": f"第 {n} 段：全年借書 1280 本，童書佔 73%。", "image": ""} for n in range(1, 5 if "簡報（PPT）" in system else 2)]})
    elif has("你負責排版"): t = J({"pages": ["bullets"] * 4})
    elif has("你負責表格"): t = J({"title": "預算", "sheets": [{"name": "預算", "columns": [{"name": "項目"}, {"name": "金額（元）", "kind": "number"}], "rows": [["買書", 30000], ["活動", 12000], ["設備", 8000], ["合計", "=SUM(B2:B4)"]]}]})
    elif has("現在是審稿", "程式碼審查", "看做好的網站畫面"): t = J({"approve": True, "issues": []})
    elif "會議書記" in system: t = "【答案】" + ("畫一張海報" if "說故事活動的海報" in all_ else "答案是 100，因為 1024 減 24 是 1000，再除以 10。") + "\n\n需要寫程式：否"
    elif "釐清需求" in system: t = J({"simple": False, "needs_code": False, "needs_draw": "說故事活動的海報" in all_, "questions": [{"q": "給誰看？", "options": ["小朋友", "大人"]}] if "說故事活動的海報" in all_ else []})
    else: t = J({"stance": "agree", "proposal": "畫一張海報" if "說故事活動的海報" in all_ else "答案是 100", "claims": []}, "同意")
    if k.get("tools") == "write":   # Claude 自己用工具寫檔
        name, body = re.search(r"<<<FILE (.+?)>>>\n(.*)\n<<<END>>>", t, re.S).groups(); path = os.path.join(k["cwd"], name); t = "好"
        with open(path, "w", encoding="utf-8") as f: f.write(body)
        if k.get("edited") is not None: k["edited"].setdefault("files", []).append(path)
    return {"text": t, "in": 5, "out": 5, "cost": 0}
if not REAL:
    providers.configured = lambda *a, **k: True; providers.quota_left = lambda *a, **k: None
    # 兩個網站講的一樣、寫法不同，每一頁都有很多連結：要看得出是同一個答案，而且查完就停
    more = "".join(f'<a href="/p{k}">地球 {k}</a>' for k in range(99)); one_page = lambda u: "".join(f"{n} 5,{i:03} {i + 10} 顆。" + "說明文字" * 20 for i, n in enumerate(PLANETS)) if u.startswith(SITE) else "Planet facts " + "".join(f"{n} 5,{i:03} kilometers, {i + 10} known moons. " + "more words " * 20 for i, n in enumerate(ENGLISH)) + "Jupiter has many more words. " * 2500   # 很長的網頁：後面都是查過的
    websearch.open_pages = lambda urls: {u: (one_page(u), more) for u in urls}
ask = providers.call if REAL else fake
def call(ai, system, prompt, cfg, **k):
    with lock:
        count[0] += 1; planet[0] += "八大行星的圖鑑" in system + prompt or "下面是 App 打開的網頁" in prompt; assert count[0] <= MOST or not REAL, f"真的 AI 已經叫了 {MOST} 次，停下來省額度（可以用 --calls= 加大）"
    r = ask(ai, system, prompt, cfg, **k)
    with lock: used[ai] = used.get(ai, 0) + r["in"] + r["out"]
    return r
providers.call = call


# ---------- 壞的成品一定要抓得到：不然全部通過也不能相信 ----------
def catches(word, f, *a):
    try: f(*a)
    except (AssertionError, SyntaxError, zipfile.BadZipFile, ET.ParseError) as x: assert word in str(x), f"抓到的不是「{word}」：{x}"; return
    raise SystemExit(f"FAIL 壞的成品沒有抓到：{word}")
def self_check(d):
    p = os.path.join(d, "s.py"); w = lambda n, t: open(os.path.join(d, n), "w", encoding="utf-8").write(t)
    w("s.py", "def median(n):\n    return 1\n"); catches("程式算錯", run_code, p, "assert median([2])==2"); w("s.py", "import os\n"); catches("沒有執行", run_code, p, ""); w("s.py", "().__class__\n"); catches("沒有執行", run_code, p, "")
    f = os.path.join(d, "h"); os.mkdir(f); w("h/index.html", ADD.replace("+x+ +y", "x+y")); assert browse(f, "a.value=2;b.value=40;add.click();return out.textContent") == "240"
    w("h/index.html", ADD.replace("const $", "boom();const $")); catches("boom", browse, f, "return 1")
    catches("待補", no_junk, "這裡待補"); catches("待補", no_junk, "（待補充）"); no_junk("尚待補充的資料有四項"); catches("1280", facts, "借書 1,300 本", ("1280",))
    b = lambda t, x: struct.pack(">I", len(x)) + t + x + struct.pack(">I", zlib.crc32(t + x)); open(os.path.join(d, "b.png"), "wb").write(b"\x89PNG\r\n\x1a\n" + b(b"IHDR", struct.pack(">IIBBBBB", 1200, 900, 8, 2, 0, 0, 0)) + b(b"IDAT", zlib.compress(b"\0" * (3601 * 900)))); catches("空白", check_png, os.path.join(d, "b.png"))

def one(name):
    t = time.time()
    try: ITEMS[name](); bad = ""
    except Exception as x: bad = f"{type(x).__name__ if not isinstance(x, AssertionError) else ''} {x}".strip() or "檢查沒過"
    print(f"{'PASS' if not bad else 'FAIL'} {name}（{time.time() - t:.0f} 秒）{bad[:500]}"); return name, bad, time.time() - t
if __name__ == "__main__":
    want = [a for a in ARGS if not a.startswith("--")] or list(ITEMS); wrong = [a for a in want if a not in ITEMS]
    if wrong: raise SystemExit(f"沒有這個項目：{'、'.join(wrong)}。可以選：{'、'.join(ITEMS)}")
    self_check(tempfile.mkdtemp()); print("PASS 檢查方法本身抓得到壞的成品")
    with ThreadPoolExecutor(3) as ex: got = list(ex.map(one, want))
    bad = [n for n, b, _ in got if b]; report = "\n".join(f"{'✗' if b else '✓'} {n}（{s:.0f} 秒）{b}" for n, b, s in got) + f"\n\n{len(got) - len(bad)} / {len(got)} 項通過\n叫 AI {count[0]} 次（上網查資料 {planet[0]} 次），用量：" + "、".join(f"{a} {n:,}" for a, n in used.items())
    if REAL: open(os.path.join(OUT, "測試報告.txt"), "w", encoding="utf-8").write(report); print("\n" + report + "\n\n成品：" + OUT)
    print("ALL OK" if not bad else "FAIL " + "、".join(bad)); sys.exit(bool(bad))
