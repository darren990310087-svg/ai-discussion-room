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
# 每個證據的強度。可信度 = 這個說法的強度相乘 ÷（1 + 每個說法各自相乘的總和），所以看的是證據有多強，不是有幾個；同一個網站只算一次。
# 官方只是比較強，不是一定對：別的證據夠強時可以贏過它。rules.py 的說明用同一套數字，要一起改
WEIGHT = {"official": 9, "web": 3, "given": 6, "maybe_official": 3.5, "maybe": 2, "weak": 1.2}
PASS = 80   # 可信度到幾 % 才放進網站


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
        out.append({"name": name, "title": str(x.get("title") or name)[:40], "from": src, "file": file, "about": str(x.get("about") or "")[:400], "fields": fields,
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


def score(ev):
    """一格的全部證據 → [(內容, 可信度 %, [網址])]，最可信的在前面。"""
    groups = []
    for value, url, kind in ev:
        g = next((g for g in groups if same(g[0], value)), None)
        if not g:
            g = [value, {}, []]
            groups.append(g)
        site = host(url) or kind   # 同一個網站說兩次還是一個證據，用比較強的那次
        g[1][site] = max(g[1].get(site, 0), WEIGHT[kind])
        if url and url not in g[2]:
            g[2].append(url)
    power = [math.prod(g[1].values()) for g in groups]
    return sorted(((g[0], round(100 * p / (1 + sum(power))), g[2]) for g, p in zip(groups, power)), key=lambda x: -x[1])


def doubts(st, names):
    """這些名稱裡，還沒有一個說法到得了 PASS 的格子 {名稱: [欄位]}。"""
    out = {}
    for n in names:
        for f in st["fields"]:
            got = score((st["rows"].get(n) or {}).get(f) or [])
            if not got or got[0][1] < PASS:
                out.setdefault(n, []).append(f)
    return out


def wrong_official(st, name, field):
    """採用的說法跟官方不同 → 官方寫的內容。"""
    ev = (st["rows"].get(name) or {}).get(field) or []
    got = score(ev)
    return next((v for v, _, kind in ev if kind == "official" and got[0][1] >= PASS and not same(v, got[0][0])), "")


def table(st):
    """一組收集來的資料 → 網站用的每一列。可信度不到 PASS 的格子留空，欄位名稱放在 _unsure。"""
    out = []
    for name in st["names"]:
        row, got = {"name": name}, {f: score(ev) for f, ev in (st["rows"].get(name) or {}).items()}
        ok = {f: got[f][0] for f in st["fields"] if got.get(f) and got[f][0][1] >= PASS}
        row.update({f: ok[f][0] if f in ok else "" for f in st["fields"]})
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
        for name in st["names"] if st["from"] != "table" else []:
            for f, title in st["fields"].items():
                got = score((st["rows"].get(name) or {}).get(f) or [])
                v, p, urls = got[0] if got else ("", 0, [])
                how = "沒有查到" if not got else "未確認，沒有放進網站" if p < PASS else "採用，但官方寫的不同，官方可能有誤" if wrong_official(st, name, f) else "採用"
                w.writerow([safe(x) for x in (st["title"], name, title, v, f"{p}%", how, " ".join(urls), "；".join(f"{a}（{b}%）{' '.join(c)}" for a, b, c in got[1:]))])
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
    """→ (採用幾格、沒有採用幾格、採用但官方寫的不同幾格)。"""
    all_, bad = len(st["names"]) * len(st["fields"]), sum(len(f) for f in doubts(st, st["names"]).values())
    return all_ - bad, bad, sum(bool(wrong_official(st, n, f)) for n in st["names"] for f in st["fields"])
