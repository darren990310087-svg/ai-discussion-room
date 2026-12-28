"""大批資料：App 分批收集、逐格核對，直接寫成網站用的資料檔。資料不經過 AI 重新抄寫，再多也不會抄錯或漏掉。
這裡只放不用叫 AI 的部分（拆檔、讀表格、比對、寫檔）；流程在 engine.py 的 collect。"""
import collections
import csv
import ctypes
import functools
import io
import json
import math
import os
import re
import time
import urllib.parse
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
PASS = 80   # 可信度到幾 % 才算確認
HINT = 70   # 到這裡就先放進網站，但要標「待確認」：例如 App 在一個網頁上親眼看到，還沒有第二個來源
LOT = 10_000    # 整頁讀網頁：一次給 AI 幾個字
PRIOR = 20   # 一開始的強度抵得過幾格實際比對：太小的話，差一兩格就會把整個網站的資料全部判成不可信
MAX_WORDS = 60   # 分類用的欄位最多幾種寫法；再多就不是分類
VOTES = 5   # 推薦、配法：看到幾份以上，「多數人用哪一種」才算數
MAX_WEIGH = 120   # 有好幾種說法時，一次最多請 AI 判斷幾格
ASK_WEB = 30   # 名稱是不是同一個，AI 看法不同的最多上網查幾組
DRY_PAGES, DRY_HITS = 16, 3   # 整頁讀：最近幾頁裡不到幾頁有資料，就不再往下讀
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
    lines = lines[next((i for i, x in enumerate(lines) if sum(bool(str(v).strip()) for v in x) > 1), 0):]   # 最上面只有一格的是整張表的標題，不是欄位名稱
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
        head = "\n".join(text.split("\n", 5)[:5])   # 第一行可能是標題，沒有分隔符號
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
def _lcmap(s, flag):
    if not s:
        return ""
    out = ctypes.create_unicode_buffer(len(s) * 2 + 2)
    n = ctypes.windll.kernel32.LCMapStringEx("zh-CN", flag, s.replace("\0", " "), -1, out, len(out), None, None, 0)
    return out.value if n else s


def fold(s):
    """繁體和簡體當成同一個字：同一份資料常常兩種都有。只拿來比對，不會寫進資料。"""
    return _lcmap(s, 0x02000000)


# Windows 一個字一個字轉，簡體裡「一個字當兩個用」的會漏掉
_TRAD = [(re.compile(a), b) for a, b in ((r"(?<![皇太王])后", "後"), (r"于", "於"), (r"范(?=[圍例疇本])", "範"), (r"(?<=[合吞兼])并", "併"), (r"并", "並"), (r"沖(?=[鋒撞擊刺突動])", "衝"),
         (r"系(?=數)", "係"), (r"(?<=[剩多其])余|余(?=[下額])", "餘"), (r"(?<=[這那哪])里|里(?=面)", "裡"), (r"制(?=[作造])", "製"), (r"(?<=[戰格決])斗", "鬥"), (r"(?<=重)復|復(?=[合雜])", "複"))]


def trad(s):
    """整段都是簡體的 → 繁體；本來就是繁體、或兩種混著寫的不動。"""
    out = _lcmap(s, 0x04000000)
    if out == s or fold(s) != s:
        return s
    for a, b in _TRAD:
        out = a.sub(b, out)
    return out


@functools.lru_cache(20_000)
def _japanese(s):
    """有好幾個假名，或有中文不用的日文漢字（猟、撃）。"""
    def has(c, code):
        try:
            return bool(c.encode(code))
        except UnicodeEncodeError:
            return False
    return len(re.findall(r"[\u3041-\u3096\u30a1-\u30fa]", s)) > 3 or any("\u4e00" <= c <= "\u9fff" and has(c, "shift_jis") and not has(c, "big5") and not has(c, "gb2312") for c in s)


def _zh(st):
    """使用者看的是不是中文；欄位名稱是照使用者的語言取的。"""
    s = "".join((st.get("title") or "", *st["fields"].values()))
    return s if re.search(r"[\u4e00-\u9fff]", s) and not _japanese(s) else ""


def _foreign(field, v, long=False):
    """中文使用者看不懂的說明：日文、韓文、整句英文。欄位本來就要外文的（原文名稱）不算；英文的專有名詞也不算，除非這一欄都是整段說明（long）。"""
    if re.search(r"原文|原名|外文|日文|日語|韓文|韓語|英文|英語", field):
        return False
    return _japanese(v) or bool(re.search(r"[\uac00-\ud7a3]", v)) or not re.search(r"[\u4e00-\u9fff]", v) and (long and bool(re.search(r"[a-zA-Z]{2}", v)) or len(re.findall(r"\b[a-z]{2,}\b", v)) > 3)


def key(s):
    return fold(gate._norm(re.sub(r"(?<=\d)\s+(?=\d)", "_", gate._flat(str(s or "")))))   # 表格裡相鄰的兩格數字不能黏成一個


_page_key = functools.lru_cache(16)(key)   # 一個網頁幾十萬字，同一頁會比對幾百次


def tail(name):
    """「SN700（M700）－絕響」這種寫法 → ({"sn700", "m700"}, "絕響")；沒有這樣寫的後半是空的。"""
    m = re.fullmatch(r"([^-－—–]+)[-－—–]\s*(.*[\u4e00-\u9fff].*)", str(name).strip())
    return ({key(x) for x in re.split(r"[()（）/／]", m[1]) if key(x)}, key(m[2])) if m and len(key(m[2])) > 1 else (set(), "")


_keys = functools.lru_cache(16)(lambda names: tuple(map(key, names)))


def _spots(page, n, names=()):
    """網頁裡寫到這個名稱的位置。後面還接著數字的是別的東西（M4 和 M416、雷霆II 和雷霆III）；清單上有更長的名稱蓋住的，寫的是那一個。
    shortcut: 後面接英文字母的（M4 和 M4A1）只靠清單分辨；網頁的空白已經拿掉，看不出是不是另一個字"""
    if not n or n not in page:
        return
    rx = re.compile((r"(?<!\d)" if n[0].isdigit() else "") + re.escape(n) + (r"(?!\d)" if n[-1].isdigit() else "(?![ivx])" if re.search("(?:^|[^a-z])[ivx]+$", n) else ""))
    longer = [(k, i.start()) for k in _keys(tuple(names)) if k != n and n in k for i in re.finditer(re.escape(n), k)]
    for m in rx.finditer(page):
        if not any(m.start() >= i and page.startswith(k, m.start() - i) for k, i in longer):
            yield m.start()


def called(page, name, names=()):
    """網頁裡怎麼叫這個東西；沒有寫到就是空的。只寫後半名稱的，前半也要在同一頁出現過。page：key 過的。names：清單上的全部名稱。"""
    heads, last = tail(name)
    has = lambda n: any(True for _ in _spots(page, n, names))
    n = key(name)
    return n if has(n) else last if has(last) and any(has(h) for h in heads) else ""


def find_name(names, x):
    """AI 寫的名稱是清單上的哪一個；分不出來就是空的。"""
    k, (heads, last) = key(x), tail(x)
    if not k:
        return ""
    if hit := next((n for n in names if key(n) == k), ""):
        return hit
    parts = [(n, key(n), *tail(n)) for n in names]
    hits = [n for n, _, h, t in parts if last and t == last and h & heads] or [n for n, a, _, t in parts if t == k or last and a == last]
    return hits[0] if len(hits) == 1 else ""


def aka(st, name):
    """這個東西在網頁上可能的寫法：清單上的名稱、別種語言的名稱。"""
    return [name, *(st.get("also") or {}).get(name, ())]


def known(st, x):
    """AI 寫的名稱是清單上的哪一個，別種語言的名稱也認得。"""
    return find_name(st["names"], x) or next((n for n in st["names"] if key(x) and key(x) in map(key, aka(st, n))), "")


def alias(st, name, x):
    """記下別種語言的名稱。已經是另一個東西的名稱就不記。"""
    x = str(x or "").strip()[:80]
    if name and len(key(x)) > 1 and not known(st, x) and len(aka(st, name)) < 6:
        st.setdefault("also", {}).setdefault(name, []).append(x)


def _take(st, n):
    """從清單拿掉一個名稱 → 它查到的東西。"""
    st["at"] -= st["names"].index(n) < st["at"]
    st["names"] = [x for x in st["names"] if x != n]
    (st.get("sift") or {}).pop(n, None)
    return st["rows"].pop(n, {})


def _drop(st, n):
    """不屬於這一組：拿掉，之後查到同樣的名稱也不會再加回來。"""
    _take(st, n)
    (st.get("also") or {}).pop(n, None)
    st.setdefault("skip", []).append(key(n))


def _into(st, n, to):
    """n 和 to 是同一個東西：併到 to，查到的和別的寫法都留著。"""
    more = [n, *(st.get("also") or {}).pop(n, ())]
    for f, ev in _take(st, n).items():
        for v, url, kind in ev:
            add(st, to, f, v, url, kind)
    for x in more:
        alias(st, to, x)


def hints(st, names=None):
    """每個名稱一行，後面接已經查到的內容：名稱翻譯不同時，看內容才分得出是不是同一個。"""
    out = []
    for n in names or st["names"]:
        got = [re.sub(r"\s+", " ", v)[:60] for f in st["fields"] for v in dict.fromkeys(e[0] for e in (st["rows"].get(n) or {}).get(f) or [])]
        out.append(n + ("｜" + "；".join(sorted(got, key=len)[:6]) if got else ""))
    return "\n".join(out)


def _groups(j, most=8):
    got = [list(dict.fromkeys(str(x).strip()[:80] for x in g if isinstance(x, str) and key(x))) for g in j["same"] if isinstance(g, list)] if isinstance(j.get("same"), list) else []
    return [g for g in got if 1 < len(g) <= most]


def unsure(st, answers):
    """整理完以後，有 AI 說是同一個、別的 AI 沒有這樣說的 → 要上網查的幾組；清單上真的列了兩次的排前面。"""
    out = {}
    for g in [g for j in answers for g in _groups(j)]:
        g = list(dict.fromkeys(known(st, x) or x for x in g if key(x) not in (st.get("skip") or [])))
        if len(g) > 1 and any(x in st["names"] for x in g):
            out.setdefault(frozenset(map(key, g)), g)
    return sorted(out.values(), key=lambda g: sum(x in st["names"] for x in g) < 2)[:ASK_WEB]


def tidy(st, answers):
    """AI 說哪些名稱是同一個東西、哪些不屬於這一組 → ([(留下的, 併進來的)], [拿掉的])。每個 AI 都這樣說才算：併錯會把兩個東西的資料混在一起。"""
    says, outs = [], []
    for j in answers:
        says.append(_groups(j))
        outs.append({key(x) for x in j["drop"] if isinstance(x, str)} if isinstance(j.get("drop"), list) else set())
    both = lambda a, b: all(any({key(a), key(b)} <= set(map(key, g)) for g in gs) for gs in says)
    joined, gone = [], []
    for g in says[0] if says else []:
        listed = [n for x in g if (n := next((n for n in st["names"] if key(n) == key(x)), ""))]
        if not listed:
            continue
        to = listed[0]
        for x in g:
            if key(x) != key(to) and both(to, x):
                if x := next((n for n in st["names"] if key(n) == key(x)), ""):
                    _into(st, x, to)
                    joined.append((to, x))
        for x in g:   # 清單上沒有的（英文名）最後才記：已經是別的東西的名稱就不會記
            if both(to, x):
                alias(st, to, x)
    if not st.get("fixed"):
        for n in [n for n in st["names"] if outs and all(key(n) in o for o in outs)]:
            _drop(st, n)
            gone.append(n)
    return joined, gone


def _said(st, n):
    """AI 或使用者對這個名稱的判斷：need、unsure、keep（使用者說要留）。之後又查到新的就不算數。"""
    s = (st.get("sift") or {}).get(n)
    return s[1] if s and (s[1] == "keep" or s[0] == sum(map(len, (st["rows"].get(n) or {}).values()))) else ""


def _bare(st, ok):
    """查到能用的欄位是這些：是不是只有名稱、幾乎什麼都還沒查到。"""
    return st["from"] == "web" and (not ok or len(ok) == 1 and len(st["fields"]) > 3 and not st.get("fixed"))


def sift(st):
    """查過了還是沒有詳細資料、還沒判斷過的名稱：可能是皮膚、活動道具這種不需要的，也可能是真的但沒查到。"""
    if st["from"] != "web" or st["file"] or st.get("fixed"):
        return []
    cells = grade(st)[0]
    bare = {n for n in st["names"] if _bare(st, [f for f, got in (cells.get(n) or {}).items() if got[0][1] >= HINT])}
    if len(bare) == len(st["names"]):   # 整組都還沒查到：是還沒查好，不是東西不對
        return []
    return [n for i, n in enumerate(st["names"]) if n in bare and (i < st["at"] or n in st["rows"]) and not _said(st, n)][:MAX_WEIGH]


def sifted(st, lot, says):
    """每個 AI 對這幾個名稱的判斷 [{第幾個: ("no"／"need"／"unsure", 理由, 跟清單上哪一個是同一個)}] → {判斷: [(名稱, 理由)]}。都說不需要才拿掉，都說需要才算需要，其他的是不確定。"""
    out = {"no": [], "need": [], "unsure": []}
    for i, n in enumerate(lot, 1):
        if not all(i in s for s in says):   # 有人漏答：下次再問
            continue
        got = {s[i][0] for s in says}
        say = got.pop() if len(got) == 1 else "unsure"
        why = next((s[i][1] for s in says if s[i][0] != "need" and s[i][1]), "")
        to = {known(st, s[i][2]) if len(s[i]) > 2 else "" for s in says}
        merge = say == "no" and len(to) == 1 and (to := to.pop()) and to != n
        if say == "no" and to == n:   # 說它跟自己重複：另一個剛剛已經併進來了，再拿掉就兩個都不見
            say = "unsure"
        twin = next((x for x in to if x and x != n), "") if say == "unsure" else ""   # 只有一個 AI 說是同一個：不能寫得像已經確定
        out[say].append((n, why := f"可能跟「{twin}」是同一個，兩個 AI 看法不同" if twin else why))
        if merge:   # 同一個東西寫了兩次：查到的要併過去，丟掉就少一個來源
            _into(st, n, to)
        elif say == "no":
            _drop(st, n)
        else:
            st.setdefault("sift", {})[n] = [sum(map(len, (st["rows"].get(n) or {}).values())), say, why]
    return out


def reopen(st):
    """使用者說要繼續查：需要但還沒查到的排到還沒查的最前面。"""
    need = [n for n in doubts(st, st["names"]) if _said(st, n) in ("need", "keep")]
    if need:
        st["at"] -= sum(n in need for n in st["names"][:st["at"]])
        rest = [n for n in st["names"] if n not in need]
        st["names"], st["done"] = rest[:st["at"]] + need + rest[st["at"]:], False


def user_says(st, drop, back):
    """使用者說這幾個不要、這幾個要留 → (拿掉的, 留下或加回來的)。"""
    gone, kept = [], []
    for x in back:
        n = known(st, x)
        if not n and key(x) in (st.get("skip") or []):
            n = x
            st["skip"].remove(key(x))
            st["names"].append(x)
            st["done"] = False
        if n:
            st.setdefault("sift", {})[n] = [0, "keep", ""]
            kept.append(n)
    for x in drop:
        if (n := known(st, x)) and n not in kept:
            _drop(st, n)
            gone.append(n)
    return gone, kept


def words(st, field):
    """分類用的欄位（武器類型、顏色）查到的每一種寫法。一直重複的短詞才算；數字、說明文字、每筆都不同的是空的。"""
    ev = [e[0] for n in st["names"] for e in (st["rows"].get(n) or {}).get(field) or []]
    short = [v for v in ev if len(v) <= 24 and not re.search(r"\d", v)]
    out = list(dict.fromkeys(short))
    return out if 1 < len(out) <= MAX_WORDS and len(short) >= max(.8 * len(ev), 2 * len(out)) else []


def settle(st, field, vals, answers):
    """AI 說哪些寫法是同一個意思（SMG、冲锋枪、衝鋒槍）→ 記下來，核對時當成同一個。每個 AI 都這樣說才算。回傳 [(統一的寫法, [其他寫法])]。"""
    says = [_groups(j, MAX_WORDS) for j in answers]
    where = lambda v: tuple(next((i for i, g in enumerate(gs) if key(v) in map(key, g)), key(v)) for gs in says)
    sets = {}
    for v in [*(x for g in says[0] for x in g if x in vals), *vals]:   # AI 排在前面的當統一的寫法
        sets.setdefault(where(v), []).append(v)
    st.setdefault("eq", {})[field] = {key(v): g[0] for g in sets.values() for v in g}
    return [(g[0], list(dict.fromkeys(v for v in g if v != g[0]))) for g in sets.values() if len(set(map(key, g))) > 1]


def _spell(st, field, v):
    return ((st.get("eq") or {}).get(field) or {}).get(key(v), v)


def _told(st, field, v):
    """外文說明 → 翻好的中文；沒翻過就是空的。只拿來顯示，核對一律用原文。"""
    return ((st.get("zh") or {}).get(field) or {}).get(key(v), "")


def untold(st):
    """只因為是外文，才沒放進中文網站的內容 → [(欄位, 原文)]。兩個以上的網站都這樣寫的也要翻，不然會輸給只有一個網站寫的中文。"""
    if not _zh(st):
        return []
    out = {}
    for n, x in grade(st)[0].items():
        for f, got in x.items():
            if f not in st.get("pick", ()):
                for v, p, _, k in got:
                    if (got[0][1] < HINT or k > 1) and _foreign(st["fields"][f], v, True) and not _told(st, f, v) and (p == HINT - 1 or _seen(st, n, f, v)):
                        out[f, key(v)] = f, v
    return list(out.values())


def tell(st, field, v, said):
    """記下翻譯。要是中文，而且數字一個都不能變。"""
    nums = lambda s: sorted(re.findall(r"\d+(?:\.\d+)?", s.replace(",", "")))
    ok = isinstance(said, str) and re.search(r"[\u4e00-\u9fff]", said) and not _foreign(field, said) and nums(said) == nums(v)
    if ok:
        st.setdefault("zh", {}).setdefault(field, {})[key(v)] = said.strip()[:600]
    return bool(ok)


def texts(st):
    """要請 AI 看內容的格子 → [(名稱, 欄位, [原文])]：還不夠可信的說明。語言、簡稱、詳細程度不同時，App 比不出是不是同一件事，也看不出錯字和短評。"""
    out, cells, kinds = [], grade(st)[0], {f for f in st["fields"] if words(st, f)}
    for n in st["names"]:
        for f, got in (cells.get(n) or {}).items():
            ev = st["rows"][n][f]
            if f in kinds or f in st.get("pick", ()) or got[0][1] >= PASS or ((st.get("read") or {}).get(n) or {}).get(f) == len(ev):
                continue
            vals = list({key(v): v for v, _, k in reversed(ev) if k in SEEN and key(v) not in _bad(st, f)}.values())[:8]
            if any(len(key(v)) >= 6 and not (amount(v) or (0, 0))[1] for v in vals):
                out.append((n, f, vals))
    return out


def _bad(st, field):
    return (st.get("bad") or {}).get(field) or ()


def _nums(t):
    return {float(x) for x in re.findall(r"\d+(?:\.\d+)?", t.replace(",", ""))}


def agree(st, lot, says):
    """每個 AI 對這幾格的看法 [{第幾格: {"same": [[1, 2]], "fix": {"1": "改好的"}, "bad": [3]}}] → (併起來幾格, 改好幾句, 不用幾句)。每個 AI 都這樣說才算。"""
    done = [0, 0, 0]
    for i, (n, f, vals) in enumerate(lot, 1):
        seen, num = [s.get(i) or {} for s in says], lambda x: int(x) if str(x).isdecimal() and 0 < int(x) <= len(vals) else 0
        lists = lambda x: x if isinstance(x, list) else []
        bad = [set(map(num, lists(s.get("bad")))) for s in seen]
        fix = [{num(k): str(v).strip()[:600] for k, v in s["fix"].items()} if isinstance(s.get("fix"), dict) else {} for s in seen]
        out = set()
        for k, v in enumerate(vals, 1):
            new = [x.get(k, "") if x.get(k) != v else "" for x in fix]
            if all(new) and all(_nums(x) == _nums(new[0]) and .6 * len(v) <= len(x) <= 1.4 * len(v) for x in new) and not _foreign(st["fields"][f], v, True) and not _foreign(st["fields"][f], new[0], True):   # 數字改得一樣才算
                st.setdefault("zh", {}).setdefault(f, {})[key(v)] = new[0]
                done[1] += 1
            elif all(k in b or x for b, x in zip(bad, new)):
                st.setdefault("bad", {}).setdefault(f, []).append(key(v))
                out.add(k)
        done[2] += len(out)
        groups = [[g for x in lists(s.get("same")) if len(g := [k for k in map(num, lists(x)) if k and k not in out]) > 1] for s in seen]
        sets = {}
        for k in dict.fromkeys([k for g in groups[0] for k in g]):
            sets.setdefault(tuple(next((j for j, g in enumerate(gs) if k in g), -k) for gs in groups), []).append(k)
        for g in sets.values():
            has = {k: _nums(_told(st, f, vals[k - 1]) or vals[k - 1]) for k in g}
            for k in sorted(g, key=lambda k: bool(_zh(st)) and _foreign(st["fields"][f], vals[k - 1], True) and not _told(st, f, vals[k - 1])):   # 還沒翻譯的最後才選；網站上顯示的那一句，每個數字都要有另一個說法也這樣寫
                both = [x for x in g if has[k] <= has[x]]
                if len(both) > 1 and (has[k] or not any(has.values())):
                    eq = st.setdefault("eq", {}).setdefault(f, {})
                    eq.update({key(vals[x - 1]): vals[k - 1] for x in both})
                    eq.update({a: eq[key(b)] for a, b in eq.items() if key(b) in eq})   # 以前併到這幾句的跟著換
                    done[0] += 1
                    break
        st.setdefault("read", {}).setdefault(n, {})[f] = len(st["rows"][n][f])
    return done


def make_official(st, hosts):
    """知道哪些是官方網站了：以前查到的也改算官方寫的。"""
    st["official"] = clean_sites(hosts)
    for e in (e for x in st["rows"].values() for ev in x.values() for e in ev if is_official(e[1], st["official"])):
        e[2] = {"web": "official", "maybe": "maybe_official"}.get(e[2], e[2])


def merge(st):
    """同一個東西列了兩次（「絕響」和「SN700（M700）－絕響」）：併成一個，查到的也併在一起。留短的：各網站前半的寫法不同，後半才一樣。"""
    for n in sorted(st["names"], key=len, reverse=True):
        rest = [x for x in st["names"] if x != n]
        heads, last = tail(n)
        same_as = [x for x in rest for h, t in [tail(x)] if last and (key(x) == last and sum(tail(y)[1] == last for y in st["names"]) == 1 or t == last and h & heads)]
        if len(same_as) != 1:
            continue
        _into(st, n, same_as[0])


_QUOTE = re.compile(r"[【】〈〉<>《》]")   # 有的抄了、有的沒抄


def _clauses(text):
    """→ 每一小句 (key, 用字, 數字)。數字和它說的東西要在同一小句：不然兩個數字對調也看不出來。"""
    out = [(key(x), gate._words(fold(gate._flat(x))), set(re.findall(gate._NUM, gate._flat(x)))) for x in re.split(r"[；;。，,、：:()（）\n|｜]|\s[/／·]\s", _QUOTE.sub("", text))]
    return [x for x in out if len(x[0]) > 1]


def near(page, name, value, names=()):
    """網頁裡，這個名稱附近真的寫著這個值。太短的值到處都有，碰巧對到不算。names：清單上的全部名稱。"""
    page, v = _page_key(page), key(value)
    n = called(page, name, names)
    if len(v) < 2 or not n:
        return False
    # 長的說明，AI 常會省掉幾個字或換標點：一小句一小句比，帶數字的都要對到，其他的對到八成
    parts = _clauses(str(value)) if len(v) >= 12 else []
    rx = re.compile((r"(?<![\d.])" if v[0].isdigit() else "") + re.escape(v) + (r"(?!\d|\.\d)" if v[-1].isdigit() else ""))
    for turn, at in zip(range(50), _spots(page, n, names)):
        lo, hi = max(0, at - 200), at + len(n) + 1200
        if rx.search(page, lo, hi):
            return True
        if parts and turn < 12 and all(d in page[lo:hi] for x in parts for d in x[2]):   # 數字都有才細比：細比慢很多
            there = _clauses(page[lo:hi])
            miss = [x for x in parts if not any(x[2] <= y[2] and (x[0] in y[0] or x[1] and len(x[1] & y[1]) >= .7 * len(x[1])) for y in there)]
            if not any(x[2] for x in miss) and sum(len(x[0]) for x in miss) <= .2 * sum(len(x[0]) for x in parts):
                return True
    return False


# 單位：同一個單位的各種寫法（fold 過，是簡體）；沒列到的單位當成一般的字
_UNITS = {u: i for i, x in enumerate(("km 公里 千米 kilometer kilometers kilometre kilometres", "m 米 公尺 meter meters metre metres", "cm 公分 厘米", "mm 毫米 公厘", "mi mile miles 英里", "kg 公斤 千克", "g 克 公克", "lb lbs 磅",
                                      "% 百分比 percent", "秒 s sec second seconds", "分钟 min minute minutes", "小时 h hr hour hours", "天 日 day days", "年 year years", "层 stack stacks", "级 等级 level", "元 块", "倍 x", "万", "亿", "million", "billion", "k")) for u in x.split()}
_SCALE = {_UNITS[u] for u in ("万", "亿", "million", "billion", "k")}   # 差很多倍：一邊有、一邊沒有，就不是同一個數字
_COUNT = {w: str(i) for i, x in enumerate(("no zero none", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")) for w in x.split()}
_COUNT.update(once="1", twice="2")
_TIMES = re.compile(r"\b(?:%s)\b" % "|".join(w for w in _COUNT if w not in ("no", "none", "one")), re.I)   # 長的說明：「an extra one」這種不是數字
_COUNT.update(zip("零一二三四五六七八九十", map(str, range(11))), 两="2")


@functools.lru_cache(20_000)
def amount(t):
    """只講一個數字的說法 → ([(數字, 單位)], 是不是只有數字和單位)；括號裡是換算的另一種寫法。其他的（沒有數字、好幾個數字、範圍）是 None。"""
    t = re.sub(r"\s+", " ", fold(gate._flat(str(t or ""))).lower()).strip(" .。")
    if re.search(r"[<>≤≥~～]|超过|不到|以上|以下|不超|less than|more than|over |under ", t):
        return None
    t = re.sub(r"\b(?:does|do)(?:n[o']?t| not) have (?:any )?", "no ", t.replace("’", "'"))
    t = re.sub(r"^(?:没有|无)(?=[^\d]{0,8}$)", "0 ", t)
    t = re.sub(r"\b(?:%s)\b" % "|".join(w for w in _COUNT if w.isascii()), lambda m: _COUNT[m[0]], t)
    t = re.sub(r"(?<![零一二两三四五六七八九十百千])([零一二两三四五六七八九十])(?=[个颗只件把座])", lambda m: _COUNT[m[1]], t)
    one = re.compile(r"(?<![\w.])([-−]?)\+?(%s)(?!\d|\.\d| ?[-–~] ?\d) ?(%s)?(?![a-z])" % (gate._NUM, "|".join(sorted(map(re.escape, _UNITS), key=len, reverse=True))))
    main, got = re.sub(r"\([^()]*\)", " ", re.sub(r"\[[^\[\]]*\]", " ", t)), []
    more = [m for x in re.findall(r"\(([^()]*)\)", t) if (m := one.fullmatch(x.strip()))]
    m = one.search(main)
    if not m or len(re.findall(gate._NUM, main)) != 1:
        return None
    for x in (m, *more):
        n = x[2] if x[2].count(".") > 1 or "-" in x[2] else f"{float(x[2]):.10g}" if len(x[2]) < 15 else x[2]
        got.append((("-" if x[1] else "") + n, _UNITS.get(x[3])))
    return got, not (main[:m.start()] + main[m.end():]).strip(" .。") and not more


def _month(t):
    """只寫年月的 → (西元年, 月)；「2026年11月底」「民國115年11月」「2026-11」是同一個月。寫到不同的月、有寫別的字就是 None。"""
    got = {(int(y) + (1911 if int(y) < 1000 else 0), int(m)) for y, m in re.findall(r"(\d{2,4}) ?年 ?(\d{1,2}) ?月", str(t or ""))}
    if m := re.fullmatch(r"\s*(\d{4})[-/](0?[1-9]|1[0-2])\s*", str(t or "")):
        return int(m[1]), int(m[2])
    rest = re.sub(r"民國|民国|西元|公元|\d{2,4} ?年 ?\d{1,2} ?月[底份]?|[\s/／、()（）]", "", str(t or ""))
    return got.pop() if len(got) == 1 and not rest else None


def _rounded(n, m):
    """「271.8」是「271.7997」四捨五入。至少四位數字、有小數才算，免得 2 和 2.4 被當成一樣。"""
    x, y = sorted((n, m), key=lambda t: len(t.partition(".")[2]))
    return len(x) > 4 and x.count(".") == y.count(".") == 1 and x == f"{float(y):.{len(x.partition('.')[2])}f}"


def _equal(a, b):
    """數字一樣、單位沒有衝突。"""
    return any((n == m or _rounded(n, m)) and (u == v or None in (u, v) and not {u, v} & _SCALE) for n, u in a[0] for m, v in b[0])


def same(a, b):
    """兩個 AI 各自查到的是不是同一件事。長的說明不會一字不差：數字要全部一樣，用字要有一半相同。"""
    x, y = key(a), key(b)
    if not x or not y:
        return False
    if x == y or _month(a) and _month(a) == _month(b):
        return True
    p, q = amount(a), amount(b)
    if p and q and (p[1] or q[1]):   # 「51118」和「51,118 公里」、「2」和「two small moons」：一邊只有數字，就只比數字
        return _equal(p, q)
    if min(len(x), len(y)) < 12:
        return False
    n, m = (sorted(re.findall(gate._NUM, _TIMES.sub(lambda x: _COUNT[x[0].lower()], gate._flat(t)))) for t in (a, b))
    if n != m or _swapped(a, b):
        return False
    if len(set(n)) > 2 and _other_words(a, b):   # 語言不同，用字比不出來：三種以上的數字全部一樣就是同一段（實測不同武器硬配四萬組，只有兩組碰巧一樣）
        return True
    w, z = gate._words(fold(gate._flat(a))), gate._words(fold(gate._flat(b)))
    return bool(w and z) and len(w & z) >= .5 * min(len(w), len(z))


_UP, _DOWN = re.compile("提高|增加|提升|上升|increas[a-z]*"), re.compile("降低|减少|下降|(?:decreas|reduc)[a-z]*")
_TURN = {"zzup", "zzdown"}


def _swapped(a, b):
    """數字都有，但說的不是同一件事：「攻擊+20%、暴傷+50%」和「攻擊+50%、暴傷+20%」、「提高20%」和「降低20%」。"""
    x, y = ([c for c in _clauses(_DOWN.sub(" zzdown ", _UP.sub(" zzup ", fold(str(t)).lower()))) if c[2] and c[1] - _TURN] for t in (a, b))
    pairs = [(p, q) for p in x for q in y if len(p[1] & q[1] - _TURN) >= .7 * max(len(p[1] - _TURN), len(q[1] - _TURN))]   # 說同一件事的小句
    if any(p[2] == q[2] and len(p[1] & _TURN) == len(q[1] & _TURN) == 1 and p[1] & _TURN != q[1] & _TURN for p, q in pairs):
        return True
    off = [(p, q) for p, q in pairs if p[2] != q[2] and not any(p is r and r[2] == t[2] for r, t in pairs)]
    return any(p[2] == t[2] and q[2] == r[2] for p, q in off for r, t in off)


def _other_words(a, b):
    """一個有中文、一個是整段英文。"""
    han, abc = [bool(re.search(r"[\u4e00-\u9fff]", t)) for t in (a, b)], [bool(re.search(r"[a-z]{3}", t, re.I)) for t in (a, b)]
    return han[0] != han[1] and abc[han.index(False)]


@functools.lru_cache(20_000)
def clash(a, b):
    """兩個說法是不是互相矛盾。短的（數字、類型）不一樣就是；長的說明本來就各寫各的，同一句話裡數字不同才是。"""
    p, q = amount(a), amount(b)
    if _month(a) and _month(a) == _month(b) or p and q and _equal(p, q) or any(x and not y and len(key(t)) >= 12 and not re.search(r"\d", t) for x, y, t in ((p, q, b), (q, p, a))):
        return False   # 數字一樣只是說法不同；一邊是數字、一邊是沒寫數字的說明，沒有得比
    if _other_words(a, b) and not (p and q):   # 「Sniper Rifle」和「狙擊槍」：語言不同，App 比不出來，不能當成矛盾
        return False
    x, y = sorted((key(a), key(b)), key=len)
    if len(x) < 12:   # 一邊只寫關鍵字「Burn」，另一邊是寫到 Burn 的整段說明：沒有矛盾
        return not (len(y) >= 30 and x in y and not re.search(r"\d", x))
    split = lambda t: [(set(re.findall(gate._NUM, p)), gate._words(re.sub(gate._NUM, "", p))) for p in re.split(r"[；;。，,、\n]", fold(gate._flat(t)))]
    return any(n and m and n != m and w and z and len(w & z) >= .7 * max(len(w), len(z)) for n, w in split(a) for m, z in split(b))


def clean_sites(v):
    """AI 列的官方網站 → 網域。"""
    out = [host(x if "//" in x else "https://" + x) for x in v if isinstance(x, str)] if isinstance(v, list) else []
    return [h for h in dict.fromkeys(out) if "." in h][:10]


# 每一筆的來源網址 App 自己會記（_source）：AI 又列成欄位的話永遠填不滿。只寫「來源」的不算，遊戲裡是指在哪裡拿得到
_WHERE = re.compile(r"(?:資料|參考|查證)?(?:來源|出處|參考)(?:的)?(?:網址|連結|網頁|網站|url)|(?:資料|參考|查證)(?:來源|出處|資料)|出處", re.I)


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
            if isinstance(f, list) and len(f) == 2 and KEY.fullmatch(str(f[0])) and f[0] not in ("name", "source") and not _WHERE.fullmatch(str(f[1]).strip()) and len(fields) < MAX_FIELDS:
                fields[f[0]] = str(f[1])[:40]
        if not fields and src != "table":
            continue
        used.add(name)
        pick = [f for f in x["pick"] if f in fields] if src == "web" and isinstance(x.get("pick"), list) else []
        st = {"name": name, "title": str(x.get("title") or name)[:40], "from": src, "pick": pick, "file": file if src != "web" or files.get(file) == "text" else "", "about": str(x.get("about") or "")[:400], "fields": fields,
                    "official": sites, "names": [], "listed": False, "rows": {}, "at": 0, "done": False}
        for n in x["names"][:30] if src == "web" and not st["file"] and isinstance(x.get("names"), list) else []:   # 固定就是這幾個的（八大行星）：[名稱, 別種語言的名稱…]
            n = [str(v).strip()[:80] for v in (n if isinstance(n, list) else [n]) if isinstance(v, str) and key(v)]
            if n and not known(st, n[0]):
                st["names"].append(n[0])
                st.update(listed=True, fixed=True)
                for v in n[1:]:
                    alias(st, n[0], v)
        out.append(st)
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
    if key(value) in map(key, ("", "未確認", "無", "不明", "unknown", "null", "none", "n/a", "-")):
        return
    ev = st["rows"].setdefault(name, {}).setdefault(field, [])
    if [value, url, kind] not in ev:
        ev.append([value, url[:300], kind])


def _sides(ev, far=lambda v: False):
    """一格的證據照說法分開：[(內容, {來源: 種類}, [網址])]。同一個網站只算一次；長說明一字不差的是互相抄的，也只算一次。"""
    out, copied = [], {}
    for value, url, kind, *raw in sorted(ev, key=lambda e: (far(e[0]), not (amount(e[0]) or (0, 0))[1])):   # 看得懂的、只有數字的排前面：其他寫法跟它比，網站上也顯示它
        g = next((g for g in out if same(g[0], value)), None)
        if not g:
            g = (value, {}, [])
            out.append(g)
        site = host(url) or kind
        raw = key(raw[0] if raw else value)   # 看原文：AI 說意思一樣、換成同一種寫法的不是互相抄
        if len(raw) >= 20:
            site = copied.setdefault(raw, site)
        if WEIGHT[kind] > WEIGHT.get(g[1].get(site), 0):
            g[1][site] = kind
        if url and url not in g[2]:
            g[2].append(url)
    return out


def _stale(st, ev, sides):
    """新舊網頁互相矛盾時，一年以上沒更新的只當參考：遊戲改版、價格、人口，舊文章寫的當時是對的，現在不是。"""
    line, dates = time.strftime("%Y-%m-%d", time.localtime(time.time() - 366 * 86400)), st.get("dates") or {}
    now = [any(u in g[2] and k in SEEN and not "" < dates.get(u, "") < line for _, u, k in ev) for g in sides]
    return [g if ok or not any(o and clash(g[0], h[0]) for h, o in zip(sides, now)) else (g[0], dict.fromkeys(g[1], "weak"), g[2]) for g, ok in sorted(zip(sides, now), key=lambda x: not x[1])]   # 一樣可信時，新的排前面


def _odds(sides, trust):
    """每個說法的可信度（0～1）。trust：{來源: 這個欄位對的機會}，只用在 App 真的在網頁上看到的。"""
    power = [math.prod(max(1, trust[s] / (1 - trust[s])) if s in trust and k in SEEN else WEIGHT[k] for s, k in g[1].items()) for g in sides]
    return [p / (1 + p + sum(q for h, q in zip(sides, power) if h is not g and clash(g[0], h[0]))) for g, p in zip(sides, power)]


def pick_find(sets):
    names = "、".join(st["title"] for st in sets if st.get("pick"))
    return f"「{names}」要數多少人用哪一種：優先找很多人各自分享的網站（玩家配裝、投票、評分清單），再找幾篇不同作者的攻略。" if names else ""


_WAY = re.compile(r"(?![東西南北上下左右前後內外正反橫直縱單雙]+向)[^\s\d]{3,}(?:向|方向)")


def vague(name):
    """「武器傷害向」「換彈方向」是方向，不是真的名稱；「東北向」「單向」不算。"""
    return bool(_WAY.fullmatch(str(name).strip()))


def vague_items(text):
    """程式或資料檔裡，拿方向當成一項一項資料的名稱。"""
    return [n for n in dict.fromkeys(re.findall(r"""["']?\b(?:name|title|label)["']?\s*:\s*["'`]([^"'`\n]{3,30})["'`]""", text)) if vague(n)]


def pick_rule(sets):
    names = "、".join(f"{st['title']}的{st['fields'][f]}" for st in sets for f in st.get("pick", ()))
    return f"\n{names}：App 要數多少人用。用陣列把每一樣分開列（[\"甲\", \"乙\"]），只寫具體的名稱，不要數量和說明，也不要寫流派或「武器傷害向」這種方向；同一頁是為哪個名稱配的就只記在那個名稱，順帶用到的不算；不同的人分享的要各自找不同的網頁，每頁一列。" if names else ""


def votes(st, name, f):
    """推薦、配法這種沒有標準答案的欄位：每個網頁算一份 → (幾份, [(內容, [用它的網址])] 多的在前, 一份通常有幾個, [(整套, 幾份)])。"""
    items, pages = {}, {}
    for v, url, kind in (st["rows"].get(name) or {}).get(f) or []:
        if url and kind in SEEN:   # App 親眼看到的才算
            v = _spell(st, f, v)
            items.setdefault(key(v), (v, []))
            pages.setdefault(url, set()).add(key(v))
            if url not in items[key(v)][1]:
                items[key(v)][1].append(url)
    sizes, sets = sorted(map(len, pages.values())), {}
    for p in pages.values():
        sets[frozenset(p)] = sets.get(frozenset(p), 0) + 1
    whole = [("、".join(x[0] for k, x in items.items() if k in s), n) for s, n in sorted(sets.items(), key=lambda x: -x[1])]
    return len(pages), sorted(items.values(), key=lambda x: -len(x[1])), sizes[len(sizes) // 2] if sizes else 0, whole


def _seen(st, name, f, value):
    """這個說法，App 有沒有在網頁或檔案上親眼看到。"""
    return any(k in SEEN and same(_spell(st, f, v), value) for v, _, k in (st["rows"].get(name) or {}).get(f) or [])


def _chosen(st, name, f):
    """AI 看過所有說法後選的；之後又查到新的就不算數，要重新判斷。"""
    c = ((st.get("chose") or {}).get(name) or {}).get(f)
    return c if c and c["n"] == len((st["rows"].get(name) or {}).get(f) or []) else None


def _popular(st, name, f):
    """推薦類的一格 → 跟 grade 一樣的格式：第一個是採用的，後面是別的選擇和多少 % 的人用。"""
    n, items, size, _ = votes(st, name, f)
    if not n:
        return []
    c = _chosen(st, name, f) or {}
    use = [x for x in items if x[0] in c.get("use", ())] or items[:size]
    urls = list(dict.fromkeys(u for x in use for u in x[1]))
    ok = n >= VOTES and c.get("sure", True)
    return [("、".join(x[0] for x in use), PASS if ok else HINT, urls, len(urls)), *((v, int(100 * len(u) / n + .5), u, len(u)) for v, u in items if (v, u) not in use)]


def weigh(st):
    """要請 AI 判斷合不合理的格子 → [(名稱, 欄位, [說法], 給 AI 看的說明)]。推薦類：有人用不同的；其他：查到的互相矛盾，還沒有一個夠可信。"""
    out, cells = [], grade(st)[0]
    for n in st["names"]:
        for f, got in (cells.get(n) or {}).items():
            if _chosen(st, n, f):
                continue
            if f in st.get("pick", ()):
                total, items, size, whole = votes(st, n, f)
                if total > 1 and len(items) > size:
                    out.append((n, f, [v for v, _ in items[:20]], f"看到 {total} 份，每份通常 {size} 個。各有多少人用：" + "；".join(f"{i}. {v}（{int(100 * len(u) / total + .5)}%，{len(u)} 份）" for i, (v, u) in enumerate(items[:20], 1))
                                + "。最多人用的整套：" + "；".join(f"{s}（{k} 份）" for s, k in whole[:3])))
                continue
            if any(real := [_seen(st, n, f, x[0]) for x in got]):   # 有親眼看到的，就不給選「那一頁其實沒有」的：AI 看到官方網址會以為可信
                got = [x for x, ok in zip(got, real) if ok]
            if got[0][1] < PASS and len(got) > 1 and got[0][2] and any(clash(got[0][0], x[0]) for x in got[1:]):
                out.append((n, f, [x[0] for x in got[:6]], "查到的說法：" + "；".join(f"{i}. {v[:200]}（{k} 個來源：{'、'.join(dict.fromkeys(map(host, urls)))[:120]}）" for i, (v, _, urls, k) in enumerate(got[:6], 1))))
    return out[:MAX_WEIGH]


def choose(st, name, f, options, answers):
    """記下判斷結果。answers：[([選第幾個], 理由)]，每個 AI 一份。兩個 AI 各自選的一樣才算；不一樣時，推薦類照最多人用的，其他的留著不採用。"""
    pick = f in st.get("pick", ())
    says = [({options[i - 1] for i in use if isinstance(i, int) and 0 < i <= len(options)}, why) for use, why in answers]
    both, most = set.intersection(*(x[0] for x in says)), max(len(x[0]) for x in says)
    sure = len(says) > 1 and bool(both) and (2 * len(both) >= most if pick else most == 1)   # 一整套十幾樣不會完全一樣：一半以上相同就算，差的照多少人用補滿
    use = sorted((v for v in options if any(v in x[0] for x in says)), key=lambda v: v not in both)[:most] if sure else []
    st.setdefault("chose", {}).setdefault(name, {})[f] = {"use": use, "sure": sure, "n": len(st["rows"][name][f]), "why": str(says[0][1])[:160] if sure else "AI 的判斷不同，先放最多人用的" if pick else ""}
    return sure


_ZERO = re.compile(r"[+-]?0+(?:[.,]0+)?\s*[%％]?")


def _unfilled(x):
    """這一筆只有一個網站寫 0，而且它把這一筆的數字全部寫 0 → 那個網站：是還沒填資料，不是真的 0。"""
    zero, real = {}, set()
    for f, ev in x.items():
        for v, url, _ in ev:
            if _ZERO.fullmatch(v.strip()):
                zero.setdefault(host(url), set()).add(f)
            elif re.search(r"\d", v):
                real.add(host(url))
    [site, *more] = list(zero) or [""]
    return site if not more and len(zero.get(site, ())) > 1 and site not in real else ""


def grade(st):
    """整組資料一起算 → ({名稱: {欄位: [(內容, 可信度 %, [網址], 有幾個不同來源)]}}, {來源: (跟別的來源比對過幾格, 一致幾格)})。
    來源可不可靠，看它跟別的來源比對的結果，每個欄位分開算：類型寫得準，不代表說明也準。這個欄位比對得不夠多時，先參考它在其他欄位的表現，但只有它一個這樣寫就不算確認。"""
    zh = _zh(st)
    long = {f: sorted(len(key(e[0])) for x in st["rows"].values() for e in x.get(f) or ()) for f in st["fields"]}
    long = {f for f, x in long.items() if x and x[len(x) // 2] >= 20}   # 這一欄多半是整段說明
    thin = lambda f, v: f in long and len(key(v)) < (6 if re.search(r"[^\W\d_a-zA-Z]", v) else 24) and not re.search(r"\d", v)   # 說明欄只抄到一個關鍵字「Burn」
    # 看不懂的說明、只有關鍵字的只當參考：排最後，不會放進網站
    far = lambda f, v: thin(f, v) or bool(zh) and not _told(st, f, v) and _foreign(st["fields"][f], v, f in long)
    empty = {n: _unfilled(x) for n, x in st["rows"].items()}
    filled = lambda n, f, ev: [e for e in ev if key(e[0]) not in _bad(st, f) and not (empty[n] and host(e[1]) == empty[n] and _ZERO.fullmatch(e[0].strip()))]
    cells = {(n, f): _stale(st, ev, _sides([[_spell(st, f, v), u, k, v] for v, u, k in ev], functools.partial(far, f))) for n in st["names"] for f, all_ in (st["rows"].get(n) or {}).items() if f in st["fields"] and f not in st.get("pick", ()) and (ev := filled(n, f, all_))}
    start = {s: WEIGHT[k] / (1 + WEIGHT[k]) for sides in cells.values() for g in sides for s, k in g[1].items() if k in SEEN}
    seen = lambda g: [s for s, k in g[1].items() if k in SEEN]
    many = [(f, sides, [not thin(f, g[0]) and (len(seen(g)) > 1 or any(set(seen(h)) - set(seen(g)) and clash(g[0], h[0]) for h in sides)) for g in sides]) for (_, f), sides in cells.items() if sum(len(seen(g)) for g in sides) > 1]
    many = [x for x in many if any(x[2])]   # 第三個：這個說法真的有別的來源可以比；各寫各的不算比對過，同一個網站前後寫的不同（新舊兩年的人口）也不算
    trust, met = {f: start for f in st["fields"]}, {}
    for _ in range(5):   # 來源可靠度和說法可信度互相影響，算幾次就穩定
        got = {f: {s: [] for s in start} for f in st["fields"]}
        for f, sides, ok in many:
            best = {}
            for g, p, can in zip(sides, _odds(sides, trust[f]), ok):
                for s in seen(g) if can else []:
                    best[s] = max(p, best.get(s, 0))   # 同一頁有新舊兩種數字：有一個跟別人一致就算對，不能因為也列了舊的就扣
            for s, p in best.items():
                got[f][s].append(p)
        mean = lambda first, x: (first * PRIOR + sum(x)) / (PRIOR + len(x))
        site = {s: mean(start[s], [p for d in got.values() for p in d[s]]) for s in start}
        trust = {f: {s: mean(site[s], x) for s, x in d.items()} for f, d in got.items()}
    out, compared = {}, {id(x): ok for _, x, ok in many}
    new = lambda f, g: list(g[1].values()) == ["web"] and len(got[f][next(iter(g[1]))]) < PRIOR   # 一個普通網站寫的，它這個欄位還沒跟別人比對過幾次
    for (n, f), sides in cells.items():
        ranked = sorted(zip(_odds(sides, trust[f]), sides), key=lambda x: (far(f, x[1][0]), -x[0]))
        out.setdefault(n, {})[f] = [(g[0], min(int(100 * p + .5), HINT - 1 if far(f, g[0]) else PASS - 1 if new(f, g) else 100), g[2], len(g[1])) for p, g in ranked]
        top = ranked[0][1]
        if out[n][f][0][1] < HINT and seen(top) and not far(f, top[0]):   # App 親眼看到的，不能因為「AI 說有、打開那一頁卻沒有」的說法就留空
            rest = [g for g in sides if g is top or set(g[1].values()) != {"weak"}]
            if len(rest) < len(sides) and 100 * _odds([top, *(g for g in rest if g is not top)], trust[f])[0] >= HINT:
                out[n][f][0] = out[n][f][0][0], HINT, *out[n][f][0][2:]
        if (c := _chosen(st, n, f)) and c["sure"] and out[n][f][0][1] < PASS:   # 沒有一個夠可信：用 AI 判斷比較合理的，但還是「待確認」
            before = out[n][f][:]
            out[n][f].sort(key=lambda x: x[0] not in c["use"])
            if out[n][f][0][0] in c["use"] and (_seen(st, n, f, out[n][f][0][0]) or not any(seen(g) for g in sides)):   # 以前的紀錄可能選了「AI 說官網有寫、App 打開卻沒有」的
                out[n][f][0] = out[n][f][0][0], HINT, *out[n][f][0][2:]
            else:
                out[n][f] = before
        for s in {s for g, can in zip(sides, compared.get(id(sides), ())) if can for s in seen(g)}:
            a, b = met.get(s, (0, 0))
            met[s] = a + 1, b + (s in seen(ranked[0][1]))
    for n in st["names"]:
        for f in st.get("pick", ()):
            if got := _popular(st, n, f):
                out.setdefault(n, {})[f] = got
    return out, met


def lean(pages):
    """[(網址, 文字)]：同一個網站三頁以上都有的選單、頁尾（連續 30 個詞一模一樣）只留第一次出現的，不重複送給 AI。"""
    out, count, kept = [], collections.Counter(), set()
    cut = [(u, host(u), text.split(" ")) for u, text in pages]
    runs = [[(h, *w[i:i + 30]) for i in range(len(w) - 29)] for _, h, w in cut]
    for r in runs:
        count.update(set(r))
    for (u, _, w), r in zip(cut, runs):
        drop = {j for i, x in enumerate(r) if count[x] > 2 and x in kept for j in range(i, i + 30)}
        kept.update(r)
        out.append((u, " ".join(x for i, x in enumerate(w) if i not in drop) if drop else " ".join(w)))
    return out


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
            for n, more in st["also"].items() if isinstance(st.get("also"), dict) else ():
                for v in more[:5] if n in x["names"] else ():
                    alias(x, n, v)
            x["pick"] = [f for f in x["fields"] if f in st["pick"]] if isinstance(st.get("pick"), list) else []
            x["skip"] = [str(v)[:80] for v in st["skip"][:MAX_ROWS]] if isinstance(st.get("skip"), list) else []
            x["sift"] = {n: [int(s[0]), s[1], str(s[2])[:200]] for n, s in st["sift"].items() if n in x["names"] and s[1] in ("need", "unsure", "keep")} if isinstance(st.get("sift"), dict) else {}
            eq = st["eq"] if isinstance(st.get("eq"), dict) else {}
            x["eq"] = {f: {str(a)[:2000]: str(b)[:MAX_VALUE] for a, b in list(eq[f].items())[:4 * MAX_ROWS]} for f in x["fields"] if isinstance(eq.get(f), dict)}
            zh = st["zh"] if isinstance(st.get("zh"), dict) else {}
            x["zh"] = {f: {str(a)[:2000]: str(b)[:600] for a, b in list(zh[f].items())[:MAX_ROWS]} for f in x["fields"] if isinstance(zh.get(f), dict)}
            bad = st["bad"] if isinstance(st.get("bad"), dict) else {}
            x["bad"] = {f: [str(v)[:2000] for v in bad[f][:MAX_ROWS]] for f in x["fields"] if isinstance(bad.get(f), list)}
            x["dates"] = {str(u)[:300]: str(t)[:10] for u, t in list(st["dates"].items())[:MAX_ROWS]} if isinstance(st.get("dates"), dict) else {}
            for n in x["names"]:
                for f in x["fields"]:
                    for v, url, kind in ((st["rows"].get(n) or {}).get(f) or [])[:300 if f in x["pick"] else 40]:
                        if kind in WEIGHT and isinstance(url, str) and (not url or host(url)):
                            add(x, n, f, v, url, kind)
            if x["rows"]:
                out.append(x)
        return {"at": min(max(float(o["at"]), 0), 4e9), "site": o.get("site") is not False, "sets": out} if out else None
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def again(st):
    """沿用以前收集的：已經沒有疑問的排前面、算查完了，剩下的再查。"""
    todo = sorted(doubts(st, st["names"]), key=lambda n: (_said(st, n) not in ("need", "keep"), n in st["rows"]))   # 需要但沒查到的先查，再來是什麼都沒有的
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
    return field not in st.get("pick", ()) and next((v for v, _, kind in (st["rows"].get(name) or {}).get(field) or [] if kind == "official" and got[0][1] >= PASS and not same(_spell(st, field, v), got[0][0])), "")


def table(st):
    """一組收集來的資料 → 網站用的每一列。可信度不到 HINT 的格子留空，欄位名稱放在 _unsure；到了 HINT、不到 PASS 的放在 _maybe。"""
    out, cells, zh = [], grade(st)[0], _zh(st)
    far = [n for n in st["names"] if zh and not st.get("fixed") and _japanese(n)]
    far = far if len(far) < .2 * len(st["names"]) else []   # 只有幾個日文名稱：是同一個東西的另一種寫法；很多就是主題本來就這樣
    for name in st["names"]:
        if name in far:
            continue
        ok = {f: got[0] for f, got in (cells.get(name) or {}).items() if got[0][1] >= HINT}
        need = _said(st, name) in ("need", "keep")
        if _bare(st, ok) and not need:   # 只有名稱、幾乎什麼都還沒查到：不放進網站
            continue
        raw = {f: v[0] for f, v in ok.items()}
        ok = {f: (_told(st, f, v[0]) or v[0], *v[1:]) for f, v in ok.items()}
        row = {"name": trad(name) if fold(zh) != zh else name, **{f: (trad(ok[f][0]) if fold(zh) != zh else ok[f][0]) if f in ok else "" for f in st["fields"]}}
        row["_source"] = next((v[2][0] for v in ok.values() if v[2]), "")
        row["_trust"] = min((v[1] for v in ok.values()), default=0)
        row["_unsure"] = [f for f in st["fields"] if f not in ok]
        row["_maybe"] = [f for f, v in ok.items() if v[1] < PASS]
        row["_why"], row["_other"] = dict.fromkeys(row["_unsure"] if need else (), "還沒查到"), {}
        for f in ok:
            c = _chosen(st, name, f) or {}
            why = c.get("why") or ""
            if f in st.get("pick", ()):
                n, items, *_ = votes(st, name, f)
                used = ok[f][0].split("、")
                part = lambda p, k: f"{p}% 的人用" if n >= VOTES else f"{k} 份用"   # 只看到一兩份就寫 100%，會以為大家都這樣用
                row["_why"][f] = (f"看到 {n} 份：" if n >= VOTES else f"只看到 {n} 份，看不出多少人用：") + "、".join(f"{v} {part(int(100 * len(u) / n + .5), len(u))}" for v, u in items if v in used) + (f"。{why}" if why else "")
                row["_other"][f] = [f"{v}（{p}%）" if n >= VOTES else f"{v}（{k} 份）" for v, p, _, k in cells[name][f][1:4]]
            elif why and (not c["use"] or raw[f] in c["use"]):   # 後來採用別的說法，以前的理由就不對了
                row["_why"][f] = why
            if ok[f][0] != raw[f] and not _foreign(st["fields"][f], raw[f], True):
                row["_why"][f] = (row["_why"].get(f, "") + f" 原文有錯字，照前後文改過，原本寫「{raw[f][:200]}」。").strip()
        if fold(zh) != zh:
            row["_why"] = {f: trad(v) for f, v in row["_why"].items()}
        out.append(row)
    return out


def write_set(folder, st, rows, site=True):
    """寫成資料檔，回傳相對路徑；內容沒變就不重寫。site：給網頁用 <script src> 載入的 .js，不是網站就寫 .json。"""
    body = {"title": st["title"], "fields": {"name": "名稱", **st["fields"]} if st["from"] != "table" else {k: k for k in (rows[0] if rows else {})}, "rows": rows}
    one = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    text = one({**body, "rows": []})[:-2] + ",\n".join(map(one, rows)) + "]}"   # 一筆一行；不能整份做好再換行，內容裡剛好有 },{ 會被切壞
    rel = os.path.join(DIR, st["name"] + (".js" if site else ".json"))
    if site:
        text = f'{MARK}\nwindow.APP_DATA = window.APP_DATA || {{}};\nwindow.APP_DATA["{st["name"]}"] = {text};'
    return rel if _put(os.path.join(folder, rel), (text + "\n").encode("utf-8", "replace")) else ""


def filled(folder, st, site=True):
    """資料夾裡這一組的資料檔是不是已經有內容。"""
    try:
        with open(os.path.join(folder, DIR, st["name"] + (".js" if site else ".json")), encoding="utf-8", errors="replace") as f:
            return '"rows":[{' in f.read()
    except OSError:
        return False


def report(folder, sets):
    """每一格的可信度和其他說法，用 Excel 打得開的表格列出來，方便使用者抽查。"""
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    safe = lambda v: "'" + v if re.match(r"[=@\t\r]|[+-](?!\d)", v) else v   # 網頁來的文字不能變成 Excel 公式
    w.writerow(["資料", "名稱", "欄位", "內容", "可信度", "結果", "來源", "其他說法", "網頁更新日期"])
    for st in sets:
        cells = grade(st)[0] if st["from"] != "table" else {}
        for name in st["names"] if st["from"] != "table" else []:
            for f, title in st["fields"].items():
                got = (cells.get(name) or {}).get(f) or []
                v, p, urls, n = got[0] if got else ("", 0, [], 0)
                how = "沒有查到" if not got else "未確認，沒有採用" if p < HINT else "待確認，有採用並標明" if p < PASS else "採用，但官方寫的不同，官方可能有誤" if wrong_official(st, name, f, got) else "採用，比對過不同來源" if n > 1 else "採用，但只有一個來源"
                if got and f in st.get("pick", ()):
                    total = votes(st, name, f)[0]
                    how, p = ("採用，看多少人用再判斷合不合理" if p >= PASS else "待確認，看到的份數太少，或 AI 的判斷不同") + f"（看到 {total} 份）", int(100 * n / total + .5)
                v = f"{zh}（原文：{v}）" if (zh := _told(st, f, v)) else v
                w.writerow([safe(x) for x in (st["title"], name, title, v, f"{p}%", how, " ".join(urls), "；".join(f"{a}（{b}%）{' '.join(c)}" for a, b, c, _ in got[1:]), max((st.get("dates") or {}).get(u, "") for u in urls) if urls else "")])
    rel = os.path.join(DIR, "核對結果.csv")
    return rel if _put(os.path.join(folder, rel), out.getvalue().encode("utf-8-sig", "replace")) else ""


# 維基類網站的工具頁：隨機頁、說明、討論…，不會有資料
_TOOL = re.compile(r"/(?:(?:special|talk|user|wikipedia|help|portal|template|file|mediawiki|project|特殊|[a-z]+_talk)(?::|%3a)|main_page/?$|(?:login|signup|register|privacy|terms|contact|about)(?:[/.]|$))", re.I)


def links(page, url, wanted):
    """網頁上連到同一個網站的連結 → (連結文字有寫到 wanted 的, 其他的)。wanted：key 過的名稱。
    有寫到名稱的：每個名稱先各一頁，同一個名稱的第二頁（別的等級、別的版本）排後面。其他的：網址在同一區的排前面。"""
    here = urllib.parse.urlsplit(url)
    folder, lang = here.path.strip("/").split("/"), re.match(r"/[a-z]{2}(?:[-_][A-Za-z]{2,4})?(?=/)", here.path)
    out = {}
    for x in page.split("<a ")[1:3000]:
        m = re.search(r"""href=["']?([^"'#?\s>\\]{1,300})""", x[:1500])
        try:
            u = urllib.parse.urlsplit(urllib.parse.urljoin(url, m[1])) if m else None
        except ValueError:
            continue
        if not u or u.scheme not in ("http", "https") or u.netloc != here.netloc or re.search(r"\.(?:png|jpe?g|gif|svg|webp|css|js|ico|zip|pdf|xml|json)$", u.path, re.I) or _TOOL.search(urllib.parse.unquote(u.path)):
            continue
        path = u.path if not lang or re.match(r"/[a-z]{2}(?:[-_][A-Za-z]{2,4})?/", u.path) else lang[0] + u.path   # 這一頁是繁中版：連結也看同一個語言版
        text = re.sub(r"""<img\b[^<>]*?\balt=["']([^"'<>]*)[^<>]*(?:>|$)""", r" \1 ", x.partition(">")[2].partition("</a")[0][:3000])   # 只有圖的連結，名稱寫在圖的說明
        text = key(re.sub(r"<[^<>]*(?:>|$)", " ", text)[:500])
        near_by = len(set(folder) & set(path.strip("/").split("/")))
        if lang and not path.startswith(lang[0] + "/") or not lang and re.match(r"/[a-z]{2}(?:[-_][A-Za-z]{2,4})?/", path):
            continue   # 別的語言版：內容一樣，不用再讀
        name = max((w for w in wanted if w in text and called(text, w)), key=len, default="")
        if name or f"{u.scheme}://{u.netloc}{path}" not in out:
            out[f"{u.scheme}://{u.netloc}{path}"] = name, -near_by
    out.pop(url, None)
    count, named = {}, []
    for u, (name, _) in out.items():
        if name:
            count[name] = count.get(name, 0) + 1
            named.append((count[name], u))
    return [u for _, u in sorted(named, key=lambda x: x[0])], sorted((u for u, x in out.items() if not x[0]), key=lambda u: out[u][1])


# 標籤頁、排行、搜尋頁，還有少了參數的論壇列表（B.php）：只有連結，很少有資料
_LIST = re.compile(r"/(?:tags?|hashtags?|search|top|rank(?:ing)?s?)(?:[/.]|$)|\.php$", re.I)


def used(sets):
    """真的查到過資料的網址。"""
    return {e[1] for st in sets for x in st["rows"].values() for ev in x.values() for e in ev}


def dry(seen, hit):
    """最近讀的網頁幾乎都沒有用：再讀下去只是浪費時間，不如一個一個查。"""
    last = seen[-DRY_PAGES:]
    return len(last) == DRY_PAGES and sum(u[:300] in hit for u in last) < DRY_HITS


def page_order(seen, hit):
    """先讀哪一頁 → 排序用的函式：列表頁最後，再來是讀了好幾頁都很少有資料的網站；其他的不同網站輪流讀，才比得出誰寫錯。"""
    read, good = {}, {}
    for u in seen:
        read[host(u)] = read.get(host(u), 0) + 1
        good[host(u)] = good.get(host(u), 0) + (u[:300] in hit)
    n = lambda u: read.get(host(u), 0)
    return lambda u: (bool(_LIST.search(urllib.parse.urlsplit(u).path)), n(u) >= 4 and good[host(u)] * 4 < n(u), n(u) // 8)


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
