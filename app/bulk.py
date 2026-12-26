"""大批資料：App 分批收集、逐格核對，直接寫成網站用的資料檔。資料不經過 AI 重新抄寫，再多也不會抄錯或漏掉。
這裡只放不用叫 AI 的部分（拆檔、讀表格、比對、寫檔）；流程在 engine.py 的 collect。"""
import csv
import io
import json
import math
import os
import re
import uuid

import convert
import gate

DIR, MARK = "app-data", "/* App 收集並核對過的資料，不要手動改這個檔案 */"
MAX_SETS, MAX_ROWS, MAX_FIELDS, BATCH, CHUNK, MAX_VALUE = 8, 500, 12, 10, 24_000, 500
MAX_TABLE = 100_000        # 使用者自己的表格最多幾列
MAX_TEXT = 4_000_000       # 附加檔最多留幾個字
PART = 600_000             # 太大的附加檔切成幾份存，一份最多幾個字（太大的檔案 AI 沒辦法指定要看哪幾行）
KEY = re.compile(r"[a-z][a-z0-9_]{0,30}")
# 每種證據一開始的強度 = 對的機會 ÷ 錯的機會。可信度 = 這個說法的強度相乘 ÷（1 + 每個說法各自相乘的總和）。
# 收集資料時，網站的強度會照它跟別的來源實際比對的結果調整（grade）；討論時沒有那麼多資料可以比，用這裡的數字（rate）。
# 官方只是一開始比較強，不是一定對：別的證據夠強，或比對後常常不一致，就會輸
WEIGHT = {"official": 9, "web": 3, "given": 6, "maybe_official": 3.5, "maybe": 2, "weak": 1.2}
SEEN = ("official", "web", "given")   # App 真的看到原文的；其他的是 AI 說的，不能拿來評網站可不可靠
PASS = 80   # 可信度到幾 % 才放進網站
PRIOR = 5   # 一開始的強度抵得過幾格實際比對：越小，越快照實際結果調整
AUDIT = 5   # 只有一個來源的，每幾筆抽一筆去找別的來源比對
SAID = {"官方": 9, "舊官方": 3, "實測": 6, "網站": 3, "憑記憶": 1.2}   # 討論時 AI 標的證據種類，rules.py 有說明


# ---------- 很大的附加檔：整份存起來，AI 可以指定要看哪一段 ----------
def spill(root, name, text, raw=b""):
    """整份存進 root/<編號>/，回傳編號；原本的內容存成 <編號>.raw，讀表格用。每一行不能太長，不然看不完整。"""
    whole = raw or text.encode("utf-8", "replace")
    if name.lower().endswith(".json"):
        try:
            text = json.dumps(json.loads(text), ensure_ascii=False, indent=1)
        except (ValueError, RecursionError):
            pass
    lines = [x[i:i + 350] for x in text[:MAX_TEXT].splitlines() for i in range(0, max(1, len(x)), 350)]
    parts, size = [[]], 0
    for x in lines:
        if size > PART:
            parts.append([])
            size = 0
        parts[-1].append(x)
        size += len(x) + 1
    sid, safe = uuid.uuid4().hex, re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)[:80]
    os.makedirs(os.path.join(root, sid))
    for n, part in enumerate(parts, 1):
        with open(os.path.join(root, sid, safe + (f"-{n:02d}" if len(parts) > 1 else "") + ".txt"), "w", encoding="utf-8", errors="replace") as f:
            f.write("\n".join(part))
    with open(os.path.join(root, sid + ".raw"), "wb") as f:
        f.write(whole)
    return sid


def full(path):
    """存起來的整份文字。"""
    out = []
    for n in sorted(os.listdir(path)):
        with open(os.path.join(path, n), encoding="utf-8") as f:
            out.append(f.read())
    return "\n".join(out)


# ---------- 使用者的表格：App 直接讀，每一列都在 ----------
def _rows(lines):
    lines = [x for x in lines if any(str(v).strip() for v in x)]
    if len(lines) < 2:
        return []
    heads, seen = [], set()
    for i, h in enumerate(lines[0], 1):
        h = str(h).strip()[:60] or f"欄{i}"
        while h in seen or h.startswith("_"):   # 同名的欄位要分得開；底線開頭的是 App 自己用的
            h = h.lstrip("_") + f"-{i}"
        seen.add(h)
        heads.append(h)
    return [{h: (str(x[i]).strip() if i < len(x) else "") for i, h in enumerate(heads)} for x in lines[1:MAX_TABLE + 1]]


def tables(name, text, raw=b""):
    """→ [(標題, [{欄位: 值}])]；不是表格就是空的。text：解碼後的文字；raw：Excel 檔的原始內容。"""
    base, ext = os.path.splitext(name)
    ext = ext.lower()
    if ext in (".xlsx", ".xlsm"):
        out, title, lines = [], base, []
        for line in [*(convert.sheet_text(raw) if raw else text).splitlines(), "## 工作表："]:
            if line.startswith("## 工作表："):
                out.append((title, _rows(lines)))
                title, lines = line[len("## 工作表："):], []
            else:
                lines.append(line.split("\t")[1:])   # 第一欄是 Excel 的列號
        return [(t, r) for t, r in out if r]
    if ext in (".csv", ".tsv"):
        head = text.split("\n", 1)[0]
        sep = "\t" if ext == ".tsv" else max(",;\t", key=head.count)
        try:
            rows = _rows(list(csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=sep)))
        except csv.Error:
            return []
        return [(base, rows)] if rows and len(rows[0]) > 1 else []
    if ext == ".json":
        try:
            j = json.loads(text)
        except (ValueError, RecursionError):
            return []
        sets = {base: j} if isinstance(j, list) else j if isinstance(j, dict) else {}
        return [(str(k), v[:MAX_TABLE]) for k, v in sets.items() if isinstance(v, list) and len(v) > 1 and all(isinstance(x, dict) for x in v)]
    return []


# ---------- 核對 ----------
def key(s):
    return gate._norm(gate._flat(str(s or "")))


def near(page, name, value):
    """網頁裡，這個名稱附近真的寫著這個值。太短的值到處都有，碰巧對到不算。"""
    page, n, v = key(page), key(name), key(value)
    if len(v) < 2 or not n:
        return False
    rx = re.compile((r"(?<![\d.])" if v[0].isdigit() else "") + re.escape(v) + (r"(?!\d|\.\d)" if v[-1].isdigit() else ""))
    at = -1
    for _ in range(50):
        at = page.find(n, at + 1)
        if at < 0:
            return False
        if rx.search(page, max(0, at - 200), at + len(n) + 1200):
            return True
    return False


def same(a, b):
    """兩個 AI 各自查到的是不是同一件事。長的說明不會一字不差：數字要全部一樣，用字要有一半相同。"""
    x, y = key(a), key(b)
    if not x or not y:
        return False
    if x == y:
        return True
    if min(len(x), len(y)) < 12:
        return False
    nums = lambda t: sorted(re.findall(gate._NUM, gate._flat(t)))
    w, z = gate._words(gate._flat(a)), gate._words(gate._flat(b))
    return nums(a) == nums(b) and bool(w and z) and len(w & z) >= .5 * min(len(w), len(z))


def clean_sites(v):
    """AI 列的官方網站 → 網域。"""
    out = [host(x if "//" in x else "https://" + x) for x in v if isinstance(x, str)] if isinstance(v, list) else []
    return [h for h in dict.fromkeys(out) if "." in h][:10]


def clean_plan(j, files):
    """AI 說要準備哪些資料 → 檢查過的清單。files：{檔名: "table" 或 "text"}。"""
    out, used = [], set()
    sites = clean_sites(j.get("official"))
    for x in j.get("sets") if isinstance(j.get("sets"), list) else []:
        if not isinstance(x, dict) or len(out) >= MAX_SETS:
            continue
        name, src, file = str(x.get("name") or "").lower(), x.get("from"), str(x.get("file") or "")
        if not KEY.fullmatch(name) or name in used or src not in ("web", "table", "text") or src != "web" and files.get(file) != src:
            continue
        fields = {}
        for f in x.get("fields") if isinstance(x.get("fields"), list) else []:
            if isinstance(f, list) and len(f) == 2 and KEY.fullmatch(str(f[0])) and f[0] not in ("name", "source") and len(fields) < MAX_FIELDS:
                fields[f[0]] = str(f[1])[:40]
        if not fields and src != "table":
            continue
        used.add(name)
        out.append({"name": name, "title": str(x.get("title") or name)[:40], "from": src, "file": file if src != "web" or files.get(file) == "text" else "", "about": str(x.get("about") or "")[:400], "fields": fields,
                    "official": sites, "names": [], "listed": False, "rows": {}, "at": 0, "done": False})
    return out


def host(url):
    m = re.match(r"https?://(?:www\.)?([^/:?#]+)", url or "", re.I)
    return m[1].lower() if m else ""


def is_official(url, sites):
    h = host(url)
    return any(h == s or h.endswith("." + s) for s in sites)


def add(st, name, field, value, url, kind):
    """記下一個證據。kind 見 WEIGHT。"""
    value = str(value if value is not None else "").strip()[:MAX_VALUE]
    if key(value) in ("", "未確認", "無", "不明", "unknown", "null", "none", "n/a", "-"):
        return
    ev = st["rows"].setdefault(name, {}).setdefault(field, [])
    if [value, url, kind] not in ev:
        ev.append([value, url[:300], kind])


def _sides(ev):
    """一格的證據照說法分開：[(內容, {來源: 種類}, [網址])]。同一個網站只算一次；長說明一字不差的是互相抄的，也只算一次。"""
    out, copied = [], {}
    for value, url, kind in ev:
        g = next((g for g in out if same(g[0], value)), None)
        if not g:
            g = (value, {}, [])
            out.append(g)
        site = host(url) or kind
        if len(key(value)) >= 20:
            site = copied.setdefault(key(value), site)
        if WEIGHT[kind] > WEIGHT.get(g[1].get(site), 0):
            g[1][site] = kind
        if url and url not in g[2]:
            g[2].append(url)
    return out


def _odds(sides, trust):
    """每個說法的可信度（0～1）。trust：{來源: 對的機會}，只用在 App 真的在網頁上看到的。"""
    power = [math.prod(trust[s] / (1 - trust[s]) if s in trust and k in SEEN else WEIGHT[k] for s, k in g[1].items()) for g in sides]
    return [p / (1 + sum(power)) for p in power]


def grade(st):
    """整組資料一起算 → ({名稱: {欄位: [(內容, 可信度 %, [網址], 有幾個不同來源)]}}, {來源: (跟別的來源比對過幾格, 一致幾格)})。
    來源可不可靠，看它跟別的來源比對的結果；沒有比對過的用一開始的強度。"""
    cells = {(n, f): _sides(ev) for n in st["names"] for f, ev in (st["rows"].get(n) or {}).items() if f in st["fields"]}
    kinds = {s: k for sides in cells.values() for g in sides for s, k in g[1].items() if k in SEEN}
    start = {s: WEIGHT[k] / (1 + WEIGHT[k]) for s, k in kinds.items()}
    many = [sides for sides in cells.values() if len({s for g in sides for s, k in g[1].items() if k in SEEN}) > 1]
    trust, met = dict(start), {}
    for _ in range(5):   # 來源可靠度和說法可信度互相影響，算幾次就穩定
        got = {s: [] for s in start}
        for sides in many:
            for g, p in zip(sides, _odds(sides, trust)):
                for s, k in g[1].items():
                    if k in SEEN:
                        got[s].append(p)
        trust = {s: (start[s] * PRIOR + sum(x)) / (PRIOR + len(x)) for s, x in got.items()}
    out = {}
    for (n, f), sides in cells.items():
        ranked = sorted(zip(_odds(sides, trust), sides), key=lambda x: -x[0])
        out.setdefault(n, {})[f] = [(g[0], int(100 * p + .5), g[2], len(g[1])) for p, g in ranked]
        if sides in many:
            for i, (_, g) in enumerate(ranked):
                for s, k in g[1].items():
                    if k in SEEN:
                        a, b = met.get(s, (0, 0))
                        met[s] = a + 1, b + (not i)
    return out, met


def doubts(st, names, cells=None):
    """這些名稱裡，還沒有一個說法到得了 PASS 的格子 {名稱: [欄位]}。"""
    cells, out = cells or grade(st)[0], {}
    for n in names:
        for f in st["fields"]:
            got = (cells.get(n) or {}).get(f)
            if not got or got[0][1] < PASS:
                out.setdefault(n, []).append(f)
    return out


def saved(o):
    """存下來或匯入的收集結果 → 檢查過的 {at, site, sets}；沒有內容就是 None。檔案可能是別人給的，格式不對的都不收。"""
    out = []
    try:
        for st in o["sets"][:MAX_SETS]:
            [x] = clean_plan({"official": [str(s) for s in st["official"]], "sets": [{"name": st["name"], "title": st["title"], "from": "web", "about": st.get("about"), "fields": [[k, v] for k, v in st["fields"].items()]}]}, {})
            x.update(names=list(dict.fromkeys(str(n).strip()[:80] for n in st["names"][:MAX_ROWS])), listed=st["listed"] is True)
            for n in x["names"]:
                for f in x["fields"]:
                    for v, url, kind in ((st["rows"].get(n) or {}).get(f) or [])[:40]:
                        if kind in WEIGHT and isinstance(url, str) and (not url or host(url)):
                            add(x, n, f, v, url, kind)
            if x["rows"]:
                out.append(x)
        return {"at": min(max(float(o["at"]), 0), 4e9), "site": o.get("site") is not False, "sets": out} if out else None
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def again(st):
    """沿用以前收集的：已經沒有疑問的排前面、算查完了，剩下的再查。"""
    todo = doubts(st, st["names"])
    st["names"] = [n for n in st["names"] if n not in todo] + list(todo)
    st["at"] = len(st["names"]) - len(todo)
    st["done"] = st["listed"] and not todo


def alone(st, names, cells=None):
    """這些名稱裡，採用了但只有一個來源的格子 {名稱: [欄位]}：這個來源寫錯的話，看不出來。"""
    cells, out = cells or grade(st)[0], {}
    for n in names:
        for f, got in (cells.get(n) or {}).items():
            if len(got) == 1 and got[0][1] >= PASS and got[0][3] == 1:
                out.setdefault(n, []).append(f)
    return out


def wrong_official(st, name, field, got):
    """採用的說法跟官方不同 → 官方寫的內容。"""
    return next((v for v, _, kind in (st["rows"].get(name) or {}).get(field) or [] if kind == "official" and got[0][1] >= PASS and not same(v, got[0][0])), "")


def table(st):
    """一組收集來的資料 → 網站用的每一列。可信度不到 PASS 的格子留空，欄位名稱放在 _unsure。"""
    out, cells = [], grade(st)[0]
    for name in st["names"]:
        ok = {f: got[0] for f, got in (cells.get(name) or {}).items() if got[0][1] >= PASS}
        if not ok and st["from"] == "web":   # 只有名稱、什麼都還沒查到：不放進網站
            continue
        row = {"name": name, **{f: ok[f][0] if f in ok else "" for f in st["fields"]}}
        row["_source"] = next((v[2][0] for v in ok.values() if v[2]), "")
        row["_trust"] = min((v[1] for v in ok.values()), default=0)
        row["_unsure"] = [f for f in st["fields"] if f not in ok]
        out.append(row)
    return out


def write_set(folder, st, rows, site=True):
    """寫成資料檔，回傳相對路徑；內容沒變就不重寫。site：給網頁用 <script src> 載入的 .js，不是網站就寫 .json。"""
    body = {"title": st["title"], "fields": {"name": "名稱", **st["fields"]} if st["from"] != "table" else {k: k for k in (rows[0] if rows else {})}, "rows": rows}
    text = json.dumps(body, ensure_ascii=False, separators=(",", ":")).replace('},{', '},\n{')
    rel = os.path.join(DIR, st["name"] + (".js" if site else ".json"))
    if site:
        text = f'{MARK}\nwindow.APP_DATA = window.APP_DATA || {{}};\nwindow.APP_DATA["{st["name"]}"] = {text};'
    return rel if _put(os.path.join(folder, rel), (text + "\n").encode("utf-8", "replace")) else ""


def report(folder, sets):
    """每一格的可信度和其他說法，用 Excel 打得開的表格列出來，方便使用者抽查。"""
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    safe = lambda v: "'" + v if re.match(r"[=@\t\r]|[+-](?!\d)", v) else v   # 網頁來的文字不能變成 Excel 公式
    w.writerow(["資料", "名稱", "欄位", "內容", "可信度", "結果", "來源", "其他說法"])
    for st in sets:
        cells = grade(st)[0] if st["from"] != "table" else {}
        for name in st["names"] if st["from"] != "table" else []:
            for f, title in st["fields"].items():
                got = (cells.get(name) or {}).get(f) or []
                v, p, urls, n = got[0] if got else ("", 0, [], 0)
                how = "沒有查到" if not got else "未確認，沒有放進網站" if p < PASS else "採用，但官方寫的不同，官方可能有誤" if wrong_official(st, name, f, got) else "採用，比對過不同來源" if n > 1 else "採用，但只有一個來源"
                w.writerow([safe(x) for x in (st["title"], name, title, v, f"{p}%", how, " ".join(urls), "；".join(f"{a}（{b}%）{' '.join(c)}" for a, b, c, _ in got[1:]))])
    rel = os.path.join(DIR, "核對結果.csv")
    return rel if _put(os.path.join(folder, rel), out.getvalue().encode("utf-8-sig", "replace")) else ""


def _put(path, data):
    try:
        with open(path, "rb") as f:
            if f.read() == data:
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)
    return True


def count(st):
    """→ (採用幾格、其中只有一個來源的幾格、沒有採用幾格、採用但官方寫的不同幾格、[(網站, 比對過幾格, 一致幾格)])。"""
    cells, met = grade(st)
    size = lambda d: sum(map(len, d.values()))
    bad = size(doubts(st, st["names"], cells))
    return (len(st["names"]) * len(st["fields"]) - bad, size(alone(st, st["names"], cells)), bad, sum(bool(wrong_official(st, n, f, got)) for n, x in cells.items() for f, got in x.items()),
            sorted(((s, *x) for s, x in met.items() if "." in s), key=lambda x: (not is_official("https://" + x[0], st["official"]), -x[1]))[:3])


# ---------- 討論時的可信度 ----------
_ONE = rf"(?:{'|'.join(sorted(SAID, key=len, reverse=True))})(?:[ :：]*[\w.-]+\.[a-zA-Z]{{2,}})?"
_MARK = re.compile(rf"\[\[\s*({_ONE}(?:\s*[、,，|｜]\s*{_ONE})*)\s*\]\]")


def rate(text):
    """AI 只標有哪些證據：[[官方 a.com、網站 b.net｜網站 c.org]]（｜後面是別的說法的證據），百分比由 App 算好換上去。"""
    def one(m):
        sides = []
        for part in re.split(r"[|｜]", m[1]):
            ev = {}
            for i, x in enumerate(re.split(r"[、,，]", part)):
                kind = next(k for k in sorted(SAID, key=len, reverse=True) if x.strip().startswith(k))
                site = x.strip()[len(kind):].strip(" :：").lower().removeprefix("www.") or (f"#{i}" if kind == "實測" else kind)   # 沒寫是哪個網站：不知道是不是同一個，只算一次
                ev[site] = max(ev.get(site, 0), SAID[kind])
            sides.append(math.prod(ev.values()))
        parts = re.split(r"\s*[|｜]\s*", m[1])
        return f"（可信度 {int(100 * sides[0] / (1 + sum(sides)) + .5)}%，依據：{parts[0]}" + (f"；別的說法的依據：{'／'.join(parts[1:])}" if parts[1:] else "") + "）"
    return _MARK.sub(one, text)
