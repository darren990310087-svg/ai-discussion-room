"""把「內容 + 設計 + 圖片」組成可編輯的 .pptx / .docx。內容來自 AI，一律當成不可信。"""
import itertools
import json
import os
import re
import secrets
import shutil
import struct
import subprocess
import tempfile
import unicodedata
import urllib.parse
import zipfile
import zlib
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from syntaxcheck import CREATE_NO_WINDOW, find_browser

LAYOUTS = {"section": "章節分隔頁，切換到下一個大段落時用",
           "steps": "流程圖：每個重點一格，依序編號、用箭頭接起來。有先後順序的內容用（2~6 個重點）",
           "cards": "卡片：每個重點一張。並列的項目、特色、對照用（2~6 個重點）",
           "numbers": "大數字：重點寫「數字：說明」（2~4 個重點）",
           "bars": "長條圖：重點寫「項目：數字和單位」，單位要一樣，比較多少時用（2~6 個重點）",
           "pie": "圓餅圖：重點寫「項目：百分比」，看各佔多少時用（2~6 個重點，加起來要是 100%）",
           "table": "表格：每個重點是一列，欄位用「｜」隔開，第一列是欄位名稱（3~10 列、2~5 欄）。同樣幾個項目要比好幾個方面時用",
           "timeline": "時間軸：重點寫「時間：事情」，照時間先後（2~6 個重點）",
           "bullets": "條列，前面幾種都不適合時才用",
           "two_column": "條列分成左右兩欄，項目很多時才用",
           "image_right": "左文右圖，需要圖片輔助說明時用",
           "image_left": "左圖右文，想讓圖片先被看到時用",
           "image_full": "大圖為主、文字很少，圖片本身就是重點時用",
           "statement": "把第一個重點放得很大，用在一句話結論、關鍵數字、請大家行動（這一頁最多 4 個重點）"}
FONTS = {"正黑體": "Microsoft JhengHei", "明體": "PMingLiU", "楷體": "DFKai-SB"}
MAX_PAGES, MAX_IMAGES = 60, 20
SHAPES = ("roundRect", "rect", "ellipse", "diamond", "chevron", "rightArrow", "leftArrow", "upArrow", "downArrow")   # 自己擺的版面可以用的形狀
# 預設的風格，跟 App 畫面同一套（ui/style.css），使用者要別種風格時由排版的 AI 整套換掉：深紫底、米白字、黃色重點，加上六個 AI 的顏色
_BG, _TEXT, _MARK, _MUTE = "1C1834", "FFF8EA", "FFC93C", "A89DCF"
_HEADING = "1F3864"   # Word 是一般文件，不套用 App 的顏色：標題用深藍
_SIX = ("D9633A", "B8810E", "1B9A76", "8A7C56", "4B7BEA", "A05AAB")
_CHART = [_SIX[i] for i in (4, 0, 2, 1, 5, 3)]   # 圖表用的順序：最大的一塊用亮的顏色
# 小圖示：PowerPoint 內建的圖形；_PATHS 是內建沒有的，畫在 100x100 的格子裡（M 起點、L 直線、A 圓弧：半徑 起始角 轉幾度、Z 封口）
ICONS = {"人": "person", "打勾": "check", "鎖": "lock", "搜尋": "search", "齒輪": "gear6", "對話": "wedgeRoundRectCallout", "文件": "flowChartMultidocument",
         "資料庫": "can", "閃電": "lightningBolt", "雲": "cloud", "星星": "star5", "愛心": "heart", "圓餅": "pie", "方塊": "cube", "太陽": "sun",
         "禁止": "noSmoking", "目標": "donut", "笑臉": "smileyFace", "上升": "upArrow", "下降": "downArrow", "交換": "swap", "加": "mathPlus",
         "警告": "triangle", "篩選": "funnel"}
_PATHS = {"swap": "M 8 22 L 60 22 L 60 8 L 92 29 L 60 50 L 60 36 L 8 36 Z M 92 64 L 40 64 L 40 50 L 8 71 L 40 92 L 40 78 L 92 78 Z",
          "person": "M 68 28 A 18 0 360 Z M 12 92 A 38 180 180 Z", "check": "M 8 52 L 22 38 L 42 57 L 78 18 L 92 32 L 42 84 Z",
          "lock": "M 25 48 L 25 32 A 25 180 180 L 75 48 L 63 48 L 63 32 A 13 0 -180 L 37 48 Z M 15 48 L 85 48 L 85 92 L 15 92 Z",
          "search": "M 75 42 A 33 0 360 Z M 64 42 A 22 0 -360 Z M 62 70 L 70 62 L 94 86 L 86 94 Z"}
_ART = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "paint-hero.png")
_IMAGE_LAYOUTS = ("image_right", "image_left", "image_full")
CHARTS = ("table", "pie", "bars")
_HEAD = re.compile(r"(.{1,16}?)(?:：|:\s)\s*(\S.*)")   # 「短標題：說明」
_VALUE = re.compile(r"(.{1,60}?)(?:：|:\s)\s*(約?\s*(\d[\d,]*(?:\.\d+)?)\s*([^\d]{0,8}))")   # 「項目：數字和單位」：項目可以比短標題長（檔名常常超過 16 個字）
_BAD_XML = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def _str(v, limit, multiline=False):
    if not isinstance(v, str):
        return ""
    v = _BAD_XML.sub("", v.replace("\r\n", "\n").replace("\r", "\n"))
    return (v if multiline else " ".join(v.split())).strip()[:limit]


def clean_page(p):
    points = [s for s in (_str(x, 120) for x in (p["points"] if isinstance(p.get("points"), list) else [])) if s]
    cut, points = max(0, len(points) - 10) or p.get("cut"), points[:10]   # 放不下的記下幾點，engine.doc_dull 會請 AI 拆頁，不能默默不見
    return {**({"cut": cut} if cut else {}), "title": _str(p.get("title"), 120), "points": points, "lead": _str(p.get("lead"), 80), "text": _str(p.get("text"), 3000, True),
            "image": "" if _cells(points) else _str(p.get("image"), 200)}   # 表格佔滿整頁，沒有地方放圖


def clean_deck(j):
    if not isinstance(j, dict) or not _str(j.get("title"), 120):
        raise ValueError("內容缺少標題")
    pages, used = [], 0
    for p in j.get("pages") if isinstance(j.get("pages"), list) else []:
        if not isinstance(p, dict):
            continue
        q = clean_page(p)
        if any(q[k] for k in q if k != "cut"):
            used += bool(q["image"])
            if used > MAX_IMAGES:
                q["image"] = ""
            pages.append(q)
        if len(pages) == MAX_PAGES:
            break
    if not pages:
        raise ValueError("沒有任何有內容的頁面")
    return {"title": _str(j["title"], 120), "subtitle": _str(j.get("subtitle"), 200), "talk": _str(j.get("talk"), 600), "pages": pages}


def _split(s):
    m = _HEAD.fullmatch(s)
    return m.groups() if m else (s, "")


def _values(points):
    """長條圖的 [(項目, 顯示的數字, 數值)]；不是「項目：數字」、單位不同或全是 0 就回傳空的，不能硬畫。"""
    got = [_VALUE.fullmatch(s) for s in points]
    if not all(got) or len({m[4].strip() for m in got}) != 1:
        return []
    rows = [(m[1], m[2], float(m[3].replace(",", ""))) for m in got]
    return rows if max((v for _, _, v in rows), default=0) > 0 else []


def _cells(points):
    """表格的 [[格子, …], …]；欄數不一樣、太多或太少就回傳空的。"""
    rows = [[c.strip() for c in re.split("[｜|]", s)] for s in points]
    return rows if 3 <= len(rows) <= 10 and len({len(r) for r in rows}) == 1 and 2 <= len(rows[0]) <= 5 else []


def _pick(name, points):
    """版型畫不出這些重點就換一個；一半以上的重點有「短標題：說明」時，條列改成卡片。"""
    n, heads = len(points), [_split(s) for s in points]
    if _cells(points):   # 寫成表格的內容，放進別的版型會看到一堆「｜」
        return "table"
    if name in ("cards", "steps", "bullets", "two_column") and 2 <= n <= 6 and _values(points):   # 每一點都只有數字：畫成圖才看得出差別
        name = "pie"
    if name == "pie":   # 不是剛好分完一整份的，畫成圓餅圖會讓人誤會
        got = _values(points) if 2 <= n <= 6 else []
        if got and got[0][1].endswith("%") and abs(sum(v for _, _, v in got) - 100) <= 1.5:
            return name
        name = "bars"
    if name == "bars" and (not 2 <= n <= 6 or not _values(points)) or \
            name == "table" or name == "timeline" and not (2 <= n <= 6 and all(d for _, d in heads)) or \
            name == "numbers" and not (2 <= n <= 4 and all(d and re.search(r"\d", h) for h, d in heads)) or \
            name in ("bullets", "two_column") and 2 * sum(bool(d) for _, d in heads) >= max(n, 2):
        name = "cards"
    return "bullets" if name in ("cards", "steps") and not 2 <= n <= 6 else name


def _lum(c):
    v = [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a, b):
    lo, hi = sorted((_lum(a), _lum(b)))
    return (hi + 0.05) / (lo + 0.05)


def _mix(a, b, k):
    return "".join(f"{round(int(a[i:i + 2], 16) * k + int(b[i:i + 2], 16) * (1 - k)):02X}" for i in (0, 2, 4))


def _on(bg):
    """底色上看得清楚的字色。深灰在中間亮度的底色上會不到 4.5，那時才用純黑。"""
    best = max(("1A1A1A", "FFFFFF"), key=lambda c: _contrast(c, bg))
    return best if _contrast(best, bg) >= 4.5 else "000000"


def own(layout):
    """AI 設計了整頁（標題也由它放）嗎。沒有標題的清單是舊紀錄：只排標題下面那一塊。"""
    return isinstance(layout, list) and any(e.get("title") for e in layout)


def _free(v, page):
    """AI 自己擺的版面 → 清理過的框；不能用就回傳空的。"""
    out, points, whole, image = [], page.get("points") or [], any(isinstance(e, dict) and e.get("title") is True for e in v[:60]), bool(page.get("image"))
    for e in v[:60]:
        try:
            x, y, w, h = [min(100.0, max(0.0, float(e[k]))) for k in "xywh"]
        except (TypeError, KeyError, ValueError, OverflowError):
            continue
        w, h = min(w, 100 - x), min(h, 100 - y)
        if not (w >= 0.3 and h >= 0.3) or e.get("image") and not image:   # nan 也會在這裡擋掉
            continue
        text, size, fill, geom = _str(e.get("text"), 300, True), e.get("size"), e.get("fill"), e.get("shape")
        q = {"x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "h": round(h, 1)}
        chart = e.get("chart") if whole and isinstance(e.get("chart"), str) else ""
        if e.get("image"):
            q["image"] = True
        elif chart:
            q["chart"] = _pick(chart if chart in CHARTS else "bars", points)
            if q["chart"] not in CHARTS:   # 重點不是「項目：數字」或表格，畫不出來
                continue
        else:
            geom = geom if isinstance(geom, str) and geom in SHAPES else ""
            fill = fill if type(fill) is int and 0 <= fill <= (13 if whole else 7) else 0 if geom and e.get("fill", 0) is not None else None   # 清理過的會再清一次：原本沒有底色的不能變成有
            what = {}
            if whole:   # 內容用指的（第幾點），不用重抄：不會抄錯，文案改了字也跟著變
                n = e.get("point")
                if e.get("title") is True or e.get("lead") is True and page.get("lead"):
                    what = {"title" if e.get("title") is True else "lead": True}
                elif type(n) is int and 1 <= n <= len(points):
                    what = {"point": n, **({"part": e["part"]} if e.get("part") in ("head", "body") else {})}
                elif isinstance(e.get("icon"), str) and e["icon"] in ICONS:
                    what = {"icon": e["icon"]}
                text = "" if what else text
                what.update({k: e[k] for k, ok in (("color", () if e.get("lead") else ("accent", "soft")), ("align", ("left", "center", "right")), ("valign", ("top", "middle", "bottom"))) if e.get(k) in ok})
            if not text and fill is None and not what.keys() & {"title", "lead", "point", "icon"}:
                continue
            most = 96 if whole else 54
            q.update(text=text, size=int(min(most, max(12, size))) if isinstance(size, (int, float)) and size == size else None if whole else 18, bold=e.get("bold") is True,
                     shape=geom or "rect", fill=0 if text and fill == 7 and not whole else fill, **what)   # 舊的版面：黃底配米白字看不清楚
        out.append(q)
    for e in out if whole else ():
        if _plain(e) or e.get("fill") is not None or not (e.get("title") or e.get("lead") or e.get("point") or e.get("text")) or e.get("align") in ("center", "right"):
            continue
        card = min((s for s in out if _plain(s) and s["shape"] in ("rect", "roundRect") and s["x"] >= 3 and s["x"] - 0.6 <= e["x"] and s["y"] - 0.6 <= e["y"]
                    and e["x"] + e["w"] <= s["x"] + s["w"] + 0.6 and e["y"] + e["h"] <= s["y"] + s["h"] + 0.6), key=lambda s: s["w"] * s["h"], default=None)
        big = e.get("title") or e.get("lead")
        to = card["x"] + (3 if big else 1.5) if card and e["x"] - card["x"] < 1 else 5.0 if big and not card and e["x"] <= 8 else e["x"]   # 卡片裡的字不能貼著邊；不在卡片裡的標題對齊左邊，翻頁時才不會跳來跳去
        if to < e["x"] + e["w"] - 5:
            e["x"], e["w"] = round(to, 1), round(e["w"] + e["x"] - to, 1)
    return out if any(e.get("text") or e.get("image") or e.get("title") for e in out) and (not image or any(e.get("image") for e in out)) else []


def clean_design(j, deck):
    j = j if isinstance(j, dict) else {}

    def color(k, default):
        v = j.get(k)
        return v.lstrip("#").upper() if isinstance(v, str) and re.fullmatch(r"#?[0-9a-fA-F]{6}", v) else default

    bg = color("bg", _BG)
    text = color("text", _TEXT)
    names = j.get("pages") if isinstance(j.get("pages"), list) else []
    layouts = []
    for i, p in enumerate(deck["pages"]):
        name = names[i] if i < len(names) else None
        free = _free(name, p) if isinstance(name, list) else None
        if free:
            layouts.append(free)
            continue
        if not isinstance(name, str) or name not in LAYOUTS:
            name = "image_right" if p["image"] else "bullets"
        if name == "section" and len(p["points"]) > 3:   # 分隔頁的字很大，重點多就放不下
            name = "cards"
        if name == "image_full" and len(p["points"]) > 2:   # 大圖下面放不下太多字
            name = "image_right"
        if (name in _IMAGE_LAYOUTS and not p["image"]) or (name == "statement" and len(p["points"]) > 4):
            name = "bullets"
        if p["image"] and name not in _IMAGE_LAYOUTS:   # 圖都畫了，版型沒有放圖的位置就會默默不見
            name = "image_right"
        layouts.append(name if name in _IMAGE_LAYOUTS else _pick(name, p["points"]))
    icons = [r if isinstance(r, list) else [] for r in (j["icons"] if isinstance(j.get("icons"), list) else [])[:len(layouts)]]
    icons = [[x if isinstance(x, str) and x in ICONS else "" for x in r[:6]] for r in icons + [[]] * (len(layouts) - len(icons))]
    font, look = j.get("font"), j.get("look")
    look = look if type(look) is int and 0 <= look < 12 else zlib.crc32(deck.get("title", "").encode("utf-8", "replace")) % 12   # 封面和裝飾用哪一套：每份簡報不同，同一份重做時不變
    cover = _free(j["cover"], {"lead": deck.get("subtitle")}) if isinstance(j.get("cover"), list) else []
    six = [c.lstrip("#").upper() for c in j["six"] if isinstance(c, str) and re.fullmatch(r"#?[0-9a-fA-F]{6}", c)] if isinstance(j.get("six"), list) else []
    more = {**({"cover": cover} if own(cover) else {}), **({"six": six} if len(six) == 6 and six != [*_SIX] else {}), **({"corner": "square"} if j.get("corner") == "square" else {}), **({"strip": False} if j.get("strip") is False else {})}
    look += (look % 4 == 0) if "six" in more else -(look % 4)   # 預設風格的封面一定是 App 的標誌；標誌是六種顏色的畫，換了顏色就用另外三套
    return {**more, "look": look, "bg": bg, "text": text if _contrast(text, bg) >= 4.5 else _on(bg), "accent": color("accent", _MARK),
            "font": font if isinstance(font, str) and font in FONTS else "正黑體", "pages": layouts, "icons": icons}


# ---------- SVG ----------

_TAGS = set("svg g path rect circle ellipse line polyline polygon text tspan defs linearGradient radialGradient stop "
            "clipPath marker title desc use".split())
_ATTRS = set("id d x y x1 y1 x2 y2 cx cy r rx ry fx fy fr dx dy width height viewBox preserveAspectRatio points transform "
             "fill fill-opacity fill-rule stroke stroke-width stroke-linecap stroke-linejoin stroke-dasharray "
             "stroke-dashoffset stroke-opacity stroke-miterlimit opacity color style font-family font-size font-weight "
             "font-style text-anchor dominant-baseline alignment-baseline letter-spacing word-spacing text-decoration "
             "rotate textLength lengthAdjust offset stop-color stop-opacity gradientUnits gradientTransform spreadMethod "
             "clipPathUnits clip-path clip-rule marker-start marker-mid marker-end markerWidth markerHeight markerUnits "
             "refX refY orient paint-order vector-effect visibility display href".split())
_SVG, _XLINK = "{http://www.w3.org/2000/svg}", "{http://www.w3.org/1999/xlink}"
_URL_OK = re.compile(r"url\(\s*(['\"]?)#[\w.:-]+\1\s*\)", re.I)


def _safe_value(name, v):
    if name == "href":
        return bool(re.fullmatch(r"#[\w.:-]+", v))
    # 反斜線是 CSS 跳脫字元，可以把 url( 藏起來
    if "\\" in v or "@" in v or (name == "style" and "image" in v.lower()):
        return False
    return len(re.findall(r"url\s*\(", v, re.I)) == len(_URL_OK.findall(v))


def _copy(el, depth=0):
    if depth > 50:
        raise ValueError("SVG 巢狀層數太多")
    new = ET.Element(el.tag.removeprefix(_SVG))
    for k, v in el.attrib.items():
        k = "href" if k == _XLINK + "href" else k
        if k in _ATTRS and _safe_value(k, v):
            new.set(k, v)
    new.text, last = el.text, None
    for c in el:
        if isinstance(c.tag, str) and c.tag.removeprefix(_SVG) in _TAGS:
            last = _copy(c, depth + 1)
            last.tail = c.tail
            new.append(last)
        elif c.tail:   # 拿掉元素，但保留它後面的文字
            if last is None:
                new.text = (new.text or "") + c.tail
            else:
                last.tail = (last.tail or "") + c.tail
    return new


def safe_svg(text):
    if not isinstance(text, str) or len(text) > 60_000:
        raise ValueError("SVG 不是文字或太大")
    if re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.I):
        raise ValueError("SVG 不可以包含 DOCTYPE 或 ENTITY")
    try:
        root = ET.fromstring(text.strip().lstrip("\ufeff"))
    except (ET.ParseError, ValueError, LookupError) as e:
        raise ValueError(f"SVG 格式錯誤：{e}") from None
    if root.tag not in ("svg", _SVG + "svg"):
        raise ValueError("最外層不是 <svg>")
    new = _copy(root)
    for m in new.iter("marker"):   # 箭頭預設會乘上線的粗細，常常大到蓋住字：一律改成固定 40
        try:
            w, h = [float(m.get(k, 3)) for k in ("markerWidth", "markerHeight")]
        except ValueError:
            continue
        if m.get("markerUnits") != "userSpaceOnUse" and 0 < w < 1000 and 0 < h < 1000:
            m.set("viewBox", m.get("viewBox") or f"0 0 {w:g} {h:g}")
            for k, v in (("markerWidth", w), ("markerHeight", h)):
                m.set(k, f"{40 * v / max(w, h):g}")
            m.set("markerUnits", "userSpaceOnUse")
    new.set("xmlns", _SVG[1:-1])
    if not re.fullmatch(r"\s*(-?[\d.]+[\s,]+){3}-?[\d.]+\s*", new.get("viewBox", "")):
        new.set("viewBox", "0 0 1200 900")
    return ET.tostring(new, encoding="unicode")


def _png_size(path):
    """(寬, 高)；不是 PNG 或讀不到就回傳 None。"""
    try:
        with open(path, "rb") as f:
            head = f.read(24)
    except (OSError, TypeError):
        return None
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    w, h = struct.unpack(">II", head[16:24])
    return (w, h) if w and h else None


# 量每一段文字：有沒有超出畫面、超出放它的方塊、跟別的字疊在一起、跟底下的圖形顏色太像、壓到線或圖案
_MEASURE = r"""const S=document.querySelector("svg"),V=S.getBoundingClientRect(),out=[],q=(t)=>"「"+t.textContent.trim().slice(0,20)+"」",B=(e)=>e.getBoundingClientRect();
const T=[...S.querySelectorAll("text")].filter((t)=>t.textContent.trim()&&B(t).width),R=[...S.querySelectorAll("rect,polygon")].filter((r)=>!r.closest("defs"));
const L=(s)=>{const m=(s.match(/[\d.]+/g)||[]).map(Number);return /^rgb/.test(s)&&(m[3]??1)>=.5?[.2126,.7152,.0722].reduce((a,k,i)=>{const v=m[i]/255;return a+k*(v<=.04045?v/12.92:((v+.055)/1.055)**2.4)},0):null};
const C=(a,b)=>(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
function look(t){const on=[],n={};let bad=0,hid=0,all=0;if(getComputedStyle(t).stroke!="none")return"";
scrollTo(0,B(t).top+scrollY-50);const b=B(t);   /* 視窗比圖矮，要捲到看得見才量得到 */
for(let x=b.left+4;x<b.right-2;x+=8)for(let y=b.top+b.height*.1;y<b.top+b.height*.82;y+=4){
const at=document.elementsFromPoint(x,y),me=at.find((e)=>t.contains(e)),ink=me&&L(getComputedStyle(me).fill);if(ink==null)continue;all++;
if(at.slice(0,at.indexOf(me)).some((e)=>{if(!e.matches("rect,circle,ellipse,path,polygon,polyline"))return;   /* 一條直線（line）可能是故意劃掉 */const s=getComputedStyle(e);
return s.opacity>=.5&&(L(s.fill)!=null&&e.isPointInFill?.(new DOMPoint(x,y).matrixTransform(e.getScreenCTM().inverse()))||L(s.stroke)!=null&&e.isPointInStroke(new DOMPoint(x,y).matrixTransform(e.getScreenCTM().inverse())))})){hid++;continue}   /* 畫在字上面的 */
if(y<b.top+b.height*.22)continue;
let l=null,c="";
for(const e of at.slice(at.indexOf(me)+1)){if(!e.matches("rect,circle,ellipse,path,polygon,polyline,line"))continue;
const s=getComputedStyle(e);c=s.stroke!="none"&&e.isPointInStroke(new DOMPoint(x,y).matrixTransform(e.getScreenCTM().inverse()))?s.stroke:s.fill;l=s.opacity<.5?null:L(c);
if(l!=null||/^url/.test(c))break}
if(l==null&&/^url/.test(c))continue;
l??=BG??(ink>.3?.03:.9);   /* 底下沒有圖形就是投影片的底色 */
if(C(l,ink)<2)bad++;
on.push(l)}
if(hid>Math.max(2,all*.015))return"被畫在上面的圖案蓋住（圖案要放在字的旁邊）";
if(bad>on.length/4)return"跟底下圖形或投影片底色的顏色太像，看不清楚";
on.forEach((l)=>n[l]=(n[l]||0)+1);const main=+Object.keys(n).sort((p,r)=>n[r]-n[p])[0];
return on.filter((l)=>C(l,main)>=1.5).length>Math.max(2,on.length*.03)?"壓到線、圖案或方塊的邊":""}
T.forEach((t,i)=>{const b=B(t),x=(b.left+b.right)/2,y=(b.top+b.bottom)/2,had=out.length;
if(b.left<V.left-4||b.right>V.right+4||b.top<V.top-4||b.bottom>V.bottom+4)out.push(q(t)+"超出畫面");
else{const[box]=[x,b.left+4].flatMap((v)=>R.filter((r)=>{const c=B(r);return r.compareDocumentPosition(t)&4&&v>c.left&&v<c.right&&y>c.top&&y<c.bottom&&c.height>b.height*.8}).map(B).sort((m,n)=>m.width*m.height-n.width*n.height));   /* 先看字的中央在哪個方塊裡：左邊可能只是碰到小圖示 */
if(box&&(b.right>box.right+4||b.left<box.left-4))out.push(q(t)+"比放它的方塊寬");
else if(box&&(b.bottom-b.height*.1>box.bottom||b.top+b.height*.14<box.top))out.push(q(t)+"超出方塊的上緣或下緣")}   /* 字框上下本來就有留白，扣掉才是字真正的位置 */
const see=look(t);scrollTo(0,0);if(see&&(had==out.length||/顏色/.test(see)))out.push(q(t)+see);
for(const o of T.slice(i+1)){const c=B(o),w=Math.min(b.right,c.right)-Math.max(b.left,c.left),h=Math.min(b.bottom,c.bottom)-Math.max(b.top,c.top);
if(w>8&&h>Math.min(b.height,c.height)*.4&&o.textContent.trim()!==t.textContent.trim())out.push(q(t)+"跟"+q(o)+"疊在一起")}});
document.title="M:"+encodeURIComponent(JSON.stringify(out.slice(0,8)))"""


def png(svg, path, bg="", tall=1.2):
    """SVG → PNG。bg：這張圖會放在什麼底色上。tall：最高可以是寬的幾倍。回傳量到的問題（文字超出畫面、疊在一起…），沒有就是空的。"""
    svg, nonce = safe_svg(svg), secrets.token_hex(16)
    w, h = [float(x) for x in re.split(r"[\s,]+", ET.fromstring(svg).get("viewBox").strip())[2:]]
    h = round(1200 * min(tall, max(0.3, h / w))) if w > 0 and h > 0 else 900   # 照圖的比例，才不會上下留一大片空白
    exe = find_browser("chrome") or find_browser("edge")
    if not exe:
        raise ValueError("找不到 Chrome 或 Edge，沒辦法把圖轉成 PNG")
    work = tempfile.mkdtemp(prefix="svg_")
    try:
        page, shot = os.path.join(work, "p.html"), os.path.join(work, "p.png")
        with open(page, "w", encoding="utf-8") as f:
            f.write('<!DOCTYPE html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" '
                    f"content=\"default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-{nonce}'\">" "<style>html,body{margin:0;overflow:hidden;"
                    "background:transparent}text,tspan{font-family:'Microsoft JhengHei',sans-serif!important}body>svg{display:block;width:1200px;height:%dpx}</style>" % h + svg + f'<script nonce="{nonce}">const BG={json.dumps(_lum(bg) if bg else None)};{_MEASURE}</script>')
        args = [exe, "--headless=new", "--do-not-de-elevate", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                "--disable-extensions", "--disable-background-networking", "--disable-sync", "--hide-scrollbars",
                f"--user-data-dir={os.path.join(work, 'profile')}", f"--window-size=1200,{h}",
                "--force-device-scale-factor=2", "--default-background-color=00000000", f"--screenshot={shot}", "--dump-dom",
                "file:///" + page.replace("\\", "/")]
        try:
            out = subprocess.run(args, capture_output=True, timeout=180, creationflags=CREATE_NO_WINDOW, stdin=subprocess.DEVNULL)
        except (subprocess.TimeoutExpired, OSError):
            raise ValueError("圖片轉檔逾時或瀏覽器無法啟動") from None
        if not _png_size(shot):
            raise ValueError("圖片轉檔失敗，瀏覽器沒有產生 PNG")
        shutil.move(shot, path)
        m = re.search(rb"<title>M:([^<]*)</title>", out.stdout or b"")
        return json.loads(urllib.parse.unquote(m[1].decode())) if m else []   # 量不到就算了，圖還是能用
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---------- 版面 ----------

_W, _H, _M = 12192000, 6858000, 685800
_FULL, _GAP, _PIC = _W - 2 * _M, 228600, 5760720   # _PIC：左右圖文版型裡，圖的寬度
_TOP, _BOTTOM = 1828800, 6172200   # 內文區上下緣；頁碼在 _BOTTOM 以下


def _lines_em(s):
    """這串字有幾個中文字寬。"""
    return sum(1 if unicodedata.east_asian_width(c) in "WF" else 0.7 if c.isupper() or c in "%@&" else 0.55 for c in s)


def _lines(s, per):
    """寬度 per（單位是一個中文字）時要幾行。英文、網址、路徑中間不會斷，整串移到下一行。"""
    n = used = 0
    for part in re.findall(r"[!-~]+|.", s):
        em = _lines_em(part)
        if used and used + em > per:
            n, used = n + 1, 0
        n, used = n + int(em / per), used + em % per if em > per else used + em
    return n + 1


def _tall(paras, w, size):
    """這些字用這個字級、排在寬度 w 裡，要多高。"""
    total = -size * 0.5
    for s, bullet in paras:
        per = max(1, (w / 12700 - (size if bullet else 0)) * 0.95 / size)
        total += _lines(s, per) * size * 1.35 + size * 0.5
    return int(total * 12700)


def _fit(paras, w, h, big, small):
    """從大到小找放得下的字級（pt）；都放不下回傳 None。"""
    return next((size for size in range(big, small - 1, -1) if _tall(paras, w, size) <= h), None)


def _kinds(design):
    """每一頁的卡片用哪一種畫法：輪流用，才不會整份都是同一種卡片。"""
    n = itertools.count(design["look"])
    return [next(n) % 4 if x == "cards" else 0 for x in design["pages"]]


class _Slide:
    """一頁投影片的所有框。一種版面一個方法，draw() 決定用哪一個。"""

    def __init__(self, page, layout, img, icons, seed, look, kind):
        self.page, self.layout, self.img, self.icons, self.seed, self.look, self.kind = page, layout, img, icons, seed, look, kind
        self.boxes, self.over, self.group = [], False, None
        self.title, self.lead = [(page["title"], False)], page.get("lead", "")
        self.points = [(s, True) for s in page.get("points", [])]
        self.heads, self.h, self.n = [_split(s) for s in page.get("points", [])], _BOTTOM - _TOP, len(self.points)
        # text 是 Word 用的完整段落，投影片只放重點；沒有重點才用它
        self.body = self.points or [(s.strip(), False) for s in page.get("text", "").split("\n") if s.strip()]

    def draw(self):
        for i, c in enumerate(_SIX):
            self.shape("rect", c, i * _W // 6, _H - 64008, _W // 6, 64008, strip=True)
        if own(self.layout):
            return self.designed()
        if self.layout in ("cover", "section"):
            return self.front()
        self.shape("rect", "accent", _M, 475488, 64008, 685800)
        self.text("title", _M + 201168, 420624, _FULL - 201168, 795528, self.title, 34, 20, "ctr")
        if self.lead:
            self.text("text", _M + 201168, 1261872, _FULL - 201168, 384048, [(self.lead, False)], 18, 12, "ctr", ink="soft")
        what, every = self.layout, all(d for _, d in self.heads)   # every：每個重點都有說明
        chart = {"table": (_cells, self.table), "pie": (_values, self.pie), "bars": (_values, self.bars)}.get(what) if isinstance(what, str) else None
        if what == "image_full" and self.img:
            self.image_full()
        elif isinstance(what, list):
            self.free()
        elif chart and chart[0](self.page["points"]):
            chart[1](_M, _TOP, _FULL, self.h)
        elif what == "timeline" and every and self.n > 1:
            self.timeline()
        elif what == "cards" and self.kind and every and self.n > 1:
            kind = 1 if self.n > 4 and self.kind == 3 or self.n > 5 else 3 if self.n == 2 and self.kind == 2 else self.kind   # 五、六個重點並排太窄；兩個重點是對照，不能一大一小
            (self.ribbons, self.focus, self.columns)[kind - 1]()
        elif what in ("cards", "steps", "timeline") and self.points:
            self.grid(numbered=what == "steps")
        elif what == "numbers" and self.points:
            self.numbers()
        elif what in _IMAGE_LAYOUTS and self.img:
            self.image_side()
        elif what == "statement" and self.body:
            self.statement()
        elif what == "two_column" and self.n > 1:
            self.two_column()
        elif self.points and self.n < 7:
            self.rows_of(0, _M, _FULL)
        elif self.body:
            self.text("text", _M, _TOP, _FULL, self.h, self.body, 28, 14, lead=True)

    def front(self):
        """封面和分章頁。"""
        if self.layout == "cover":
            self.cover()
            wide = _W - 4389120 - _M - 365760
        else:
            wide = 8229600
            for i, c in enumerate(_SIX):
                self.shape("rect", _SIX[(i + self.seed) % 6], _W - 2286000 + i * 381000, 0, 381000, _H - (0, 1828800, 640080, 2743200, 1188720, 320040)[(i + self.seed) % 6])
        self.text("title", _M, 1371600, wide, 2286000, self.title, 50, 24, "b")
        self.shape("rect", "accent", _M, 3840480, 914400, 54864)
        self.body = ([(self.lead, False)] if self.lead else []) + self.body
        if self.body:
            self.text("text", _M, 4114800, wide, _BOTTOM - 4114800, self.body, 24, 14, ink="soft")

    def image_full(self):
        """一張大圖，下面一行說明。"""
        end = _BOTTOM - 868680 if self.body else _BOTTOM
        self.picture(_M, _TOP, _FULL, end - _TOP)
        if self.body:
            self.text("text", _M, end + 137160, _FULL, _BOTTOM - end - 137160, self.body, 20, 14)

    def image_side(self):
        """圖在一邊，重點在另一邊。"""
        left, wide = self.layout == "image_left", _FULL - _PIC - _GAP
        self.picture(_M if left else _W - _M - _PIC, _TOP, _PIC, self.h)
        x = _W - _M - wide if left else _M
        if self.points:
            self.rows_of(0, x, wide)
        elif self.body:
            self.text("text", x, _TOP, wide, self.h, self.body, 28, 14)

    def free(self):
        """AI 自己擺的：位置是標題下方這塊區域的百分比。"""
        for e in self.layout:
            x, y, w, hh = _M + e["x"] * _FULL / 100, _TOP + e["y"] * self.h / 100, e["w"] * _FULL / 100, e["h"] * self.h / 100
            if e.get("image"):
                if self.img:
                    self.picture(x, y, w, hh)
                continue
            if e["fill"] is not None:
                self.shape(e["shape"], ("card", *(f"card{i}" for i in range(6)), "accent")[e["fill"]], x, y, w, hh)
            if e["text"]:
                pad = min(91440, w * 0.05) if e["fill"] is not None else 0
                self.text("text", x + pad, y, w - 2 * pad, hh, [(s, False) for s in e["text"].split("\n") if s.strip()], e["size"], 12, "ctr",
                     **({"ink": "head", "bold": True} if e["bold"] else {}), align="ctr" if e["fill"] is not None else "l")

    def timeline(self):
        """時間軸：上面是時間，下面是發生的事。"""
        w, pad = (_FULL - _GAP * (self.n - 1)) // self.n, 182880
        hs, ds = self.sizes(lambda a, b: all(self.tall(t, w, a) <= 548640 and self.tall(d, w - 2 * pad, b) <= self.h - 1554480 for t, d in self.heads), 28)
        high = max(1371600, max(self.tall(d, w - 2 * pad, ds) for _, d in self.heads) + 2 * pad)
        y0 = _TOP + max(0, self.h - high - 1143000) // 3
        self.shape("rect", "line", _M, y0 + 749808, _FULL, 25400)
        for i, (t, d) in enumerate(self.heads):
            x = _M + i * (w + _GAP)
            self.text("text", x, y0, w, 548640, [(t, False)], 0, 14, "b", hs, ink="head", bold=True)
            self.shape("ellipse", self.hue(i), x, y0 + 653796, 217424, 217424)
            self.bind()
            self.surface(x, y0 + 1051560, w, high)
            self.text("text", x + pad, y0 + 1051560 + pad, w - 2 * pad, high - 2 * pad, [(d, False)], 0, 12, size=ds)
            self.bind(False)

    def numbers(self):
        """大數字。"""
        w = (_FULL - _GAP * (self.n - 1)) // self.n
        tw, high = w - 457200, 3200400
        hs, ds = self.same([(t, tw, 1097280) for t, _ in self.heads], 60, 24), self.same([(d, tw, 1463040) for _, d in self.heads], 20, 12)
        for i, (t, d) in enumerate(self.heads):
            x, y = _M + i * (w + _GAP), _TOP + (self.h - high) // 3
            self.bind()
            self.surface(x, y, w, high)
            self.shape("rect", self.hue(i), x + 228600, y + 228600, 457200, 64008)
            self.text("text", x + 228600, y + 365760, tw, 1097280, [(t, False)], 0, 24, "ctr", hs, ink="head", bold=True)
            self.text("text", x + 228600, y + 1554480, tw, 1463040, [(d, False)], 0, 12, size=ds, ink="soft")
        self.bind(False)

    def statement(self):
        """一句話放大，其他的放下面。"""
        high = 1920240 if self.n > 1 else self.h * 2 // 3
        self.bind()
        self.surface(_M, _TOP, _FULL, high, f"card{self.seed % 6}")
        self.shape("rect", "accent", _M + 320040, _TOP + 320040, 64008, high - 640080)
        self.text("text", _M + 594360, _TOP + 137160, _FULL - 914400, high - 274320, [((self.points or self.body)[0][0], False)], 44, 20, "ctr", bold=True)
        self.bind(False)
        if self.n > 1:
            self.grid(1, _TOP + high + _GAP, self.h - high - _GAP)
        elif len(self.body) > 1:
            self.text("text", _M, _TOP + high + _GAP, _FULL, self.h - high - _GAP, self.body[1:], 22, 14)

    def two_column(self):
        """兩欄條列。"""
        half, w = (self.n + 1) // 2, (_FULL - 457200) // 2
        size = min(_fit(self.points[a:b], w, self.h, 24, 12) or 0 for a, b in ((0, half), (half, self.n)))
        self.over |= not size
        for x, some in ((_M, self.points[:half]), (_M + w + 457200, self.points[half:])):
            self.text("text", x, _TOP, w, self.h, some, 0, 12, size=size or 12, lead=True)
        self.shape("rect", "line", _M + w + 228600, _TOP, 12700, self.h)

    def bind(self, on=True):
        """接下來的框算同一張卡片：使用者要搬時整張一起動。"""
        self.group = len(self.boxes) if on else None

    def text(self, kind, x, y, w, h, paras, big, small, anchor="t", size=0, **more):
        size = size or _fit(paras, w, h, big, small)
        self.over |= size is None
        self.boxes.append({"kind": kind, "rect": (int(x), int(y), int(w), int(h)), "paras": paras, "size": size or small, "anchor": anchor, "group": self.group, **more})

    def shape(self, geom, fill, x, y, w, h, line=0, **more):
        self.boxes.append({"kind": "shape", "geom": geom, "fill": fill, "rect": (int(x), int(y), int(w), int(h)), "line": line, "group": self.group, **more})

    def surface(self, x, y, w, h, fill="card"):
        self.shape("roundRect", fill, x, y, w, h)

    def icon(self, i):
        return ICONS[self.icons[i]] if i < len(self.icons) and self.icons[i] else ""

    def hue(self, i):
        return _SIX[(i + self.seed) % 6]

    def badge(self, i, x, y, d, label=""):
        """有顏色的圓：有指定的字就放字，不然放小圖示，都沒有就放短標題的第一個字。"""
        self.shape("ellipse", self.hue(i), x, y, d, d)
        if self.icon(i) and not label:
            self.shape(self.icon(i), "by" + self.hue(i), x + d * 0.25, y + d * 0.25, d * 0.5, d * 0.5)
        else:
            self.text("text", x, y, d, d, [(label or self.heads[i][0][:1], False)], 0, 8, "ctr", int(d // 28000), ink="by" + self.hue(i), bold=True, align="ctr")

    def sizes(self, fits, big=24):
        """短標題和說明的字級：說明固定是短標題的八成，每一格都放得下。"""
        for hs in range(big, 13, -1):
            if fits(hs, max(12, hs * 4 // 5)):
                return hs, max(12, hs * 4 // 5)
        self.over = True
        return 14, 12

    def same(self, items, big, small):
        """[(文字, 寬, 高)] 全部放得下的同一個字級。"""
        got = [_fit([(s, False)], w, h, big, small) for s, w, h in items if s]
        self.over |= None in got
        return min((x or small for x in got), default=big)

    def tall(self, s, w, size):
        return _tall([(s, False)], w, size) if s else 0

    def rows_of(self, first, x, w):
        """一列一個重點，一樣高、對齊：左邊圖示，右邊短標題在上、說明在下。"""
        items, pad = self.heads[first:], 137160
        gap = 137160 if len(items) < 4 else 91440
        high = min(1234440, (self.h - gap * (len(items) - 1)) // len(items))
        dot = min(502920, high - 182880)
        tx, tw = pad * 2 + dot, w - pad * 3 - dot
        fits = lambda a, b, air: all(self.tall(t, tw, a) + self.tall(d, tw, b) <= high - air for t, d in items)
        air = 182880 if fits(16, 12, 182880) else 91440   # 字不要貼著卡片上下緣；字太多時才擠一點
        hs, ds = self.sizes(lambda a, b: fits(a, b, air), 22)
        y0 = _TOP + (self.h - high * len(items) - gap * (len(items) - 1)) // 3
        for i, (t, d) in enumerate(items):
            y, a, b = y0 + i * (high + gap), self.tall(t, tw, hs), self.tall(d, tw, ds)
            top = y + (high - a - b) // 2
            self.bind()
            self.surface(x, y, w, high)
            self.badge(first + i, x + pad, y + (high - dot) // 2, dot)
            self.text("text", x + tx, top, tw, a, [(t, False)], 0, 14, size=hs, bold=bool(d))
            if d:
                self.text("text", x + tx, top + a, tw, b, [(d, False)], 0, 12, size=ds, ink="soft")
        self.bind(False)

    def grid(self, first=0, y0=0, room=0, numbered=False):
        """卡片排成整齊的格子：圖示和短標題在上、說明在下。numbered：流程，加上編號和箭頭。"""
        items, room, y0 = self.heads[first:], room or self.h, y0 or _TOP
        m, gap, pad, dot = len(items), 365760 if numbered else _GAP, 228600, 502920
        cols = m if m < 4 else 2 if m == 4 else 3
        rows = [range(m)[i:i + cols] for i in range(0, m, cols)]
        w, most, side = (_FULL - gap * (cols - 1)) // cols, (room - _GAP * (len(rows) - 1)) // len(rows), dot + 137160
        tw = w - 2 * pad
        hs, ds = self.sizes(lambda a, b: all(self.tall(t, tw - side, a) <= dot and self.tall(d, tw, b) <= most - 2 * pad - side for t, d in items), 28 if len(rows) == 1 else 24)
        need = max(self.tall(d, tw, ds) for _, d in items)
        high = min(most, max(2 * pad + dot + (137160 + need if need else 0), (2286000 if len(rows) == 1 else 1737360) if need else 0))
        y0 += (room - high * len(rows) - _GAP * (len(rows) - 1)) // 3   # 偏上一點，看起來才在中間
        for r, row in enumerate(rows):
            wide = (_FULL - gap * (len(row) - 1)) // len(row)
            for k, i in enumerate(row):
                x, y, (t, d) = _M + k * (wide + gap), y0 + r * (high + _GAP), items[i]
                self.bind()
                self.surface(x, y, wide, high)
                self.badge(first + i, x + pad, y + pad, dot, str(i + 1) if numbered else "")
                self.text("text", x + pad + side, y + pad, wide - 2 * pad - side, dot, [(t, False)], 0, 14, "ctr", hs, bold=True)
                if d:
                    self.text("text", x + pad, y + pad + side, wide - 2 * pad, high - 2 * pad - side, [(d, False)], 0, 12, size=ds, ink="soft")
                self.bind(False)
                if numbered and k < len(row) - 1:
                    self.shape("chevron", "accent", x + wide + (gap - 164592) // 2, y + (high - 292608) // 2, 164592, 292608)

    def ribbons(self):
        """左邊有顏色的短標題、右邊說明，一條一條疊下來。"""
        gap, wide = 118872, 2926080
        high = min(1051560, (self.h - gap * (self.n - 1)) // self.n)
        hs, ds = self.sizes(lambda a, b: all(self.tall(t, wide - 822960, a) <= high - 91440 and self.tall(d, _FULL - wide - 457200, b) <= high - 91440 for t, d in self.heads))
        for i, (t, d) in enumerate(self.heads):
            y, c = _TOP + (self.h - high * self.n - gap * (self.n - 1)) // 3 + i * (high + gap), self.hue(i)
            self.bind()
            self.surface(_M, y, _FULL, high)
            self.surface(_M, y, wide, high, c)
            if self.icon(i):
                self.shape(self.icon(i), "on" + c, _M + 182880, y + (high - 365760) // 2, 365760, 365760)
            self.text("text", _M + 685800, y + 45720, wide - 822960, high - 91440, [(t, False)], 0, 14, "ctr", hs, ink="on" + c, bold=True)
            self.text("text", _M + wide + 228600, y + 45720, _FULL - wide - 457200, high - 91440, [(d, False)], 0, 12, "ctr", ds)
        self.bind(False)

    def focus(self):
        """第一個重點放大在左邊，其他的疊在右邊。"""
        (t, d), wide, pad = self.heads[0], 4297680, 320040
        self.bind()
        self.surface(_M, _TOP, wide, self.h, f"card{self.seed % 6}")
        self.badge(0, _M + pad, _TOP + pad, 914400)
        hs, ds = self.sizes(lambda a, b: self.tall(t, wide - 2 * pad, a) <= 914400 and self.tall(d, wide - 2 * pad, b) <= self.h - 2606040, 32)
        self.text("text", _M + pad, _TOP + 1371600, wide - 2 * pad, 914400, [(t, False)], 0, 14, "b", hs, ink="head", bold=True)
        self.text("text", _M + pad, _TOP + 2377440, wide - 2 * pad, self.h - 2606040, [(d, False)], 0, 12, size=ds)
        self.bind(False)
        self.rows_of(1, _M + wide + _GAP, _FULL - wide - _GAP)

    def columns(self):
        """沒有外框：圖示在上，短標題和說明在下，中間用細線隔開。"""
        gap, dot = 457200, 914400
        w = (_FULL - gap * (self.n - 1)) // self.n
        hs, ds = self.sizes(lambda a, b: all(self.tall(t, w, a) <= 685800 and self.tall(d, w, b) <= self.h - 2011680 for t, d in self.heads), 28)
        y0 = _TOP + max(0, self.h - 2011680 - max(self.tall(d, w, ds) for _, d in self.heads)) // 3
        for i, (t, d) in enumerate(self.heads):
            x = _M + i * (w + gap)
            self.badge(i, x, y0, dot)
            self.text("text", x, y0 + 1051560, w, 685800, [(t, False)], 0, 14, "ctr", hs, bold=True)
            self.text("text", x, y0 + 1828800, w, _BOTTOM - y0 - 1828800, [(d, False)], 0, 12, size=ds, ink="soft")
            if i:
                self.shape("rect", "line", x - gap // 2, y0, 12700, self.h - 2 * (y0 - _TOP))

    def picture(self, x, y, w, h):
        x, y, w, h = map(int, (x, y, w, h))   # 有小數或負數，PowerPoint 就打不開整份檔案
        pad = min(137160, min(w, h) // 4)
        k = min((w - 2 * pad) / self.img[0], (h - 2 * pad) / self.img[1])
        cx, cy = int(self.img[0] * k), int(self.img[1] * k)
        self.bind()
        self.surface(x, y, w, h)
        self.boxes.append({"kind": "image", "rect": (x + (w - cx) // 2, y + (h - cy) // 2, cx, cy), "group": self.group})
        self.bind(False)

    def cover(self):
        """封面右邊的圖，四種。"""
        x0, wide = _W - 4389120, 4389120
        if self.look % 4 == 0:
            self.boxes.append({"kind": "art", "rect": (_W - _M - 3330000, 723900, 3330000, 5411250)})
        elif self.look % 4 == 1:   # 六條從上面垂下來的顏色
            for i, high in enumerate((4206240, 5577840, 3291840, 4937760, 2468880, 3931920)):
                self.shape("rect", _SIX[(i + self.look) % 6], x0 + i * wide // 6, 0, wide // 6, high)
        elif self.look % 4 == 2:   # 六個大圓點
            for i in range(6):
                self.shape("ellipse", _SIX[(i + self.look) % 6], x0 + i % 2 * 1965960, 822960 + i // 2 * 1783080, 1645920, 1645920)
        else:   # 六層往右下推的色塊
            for i in range(6):
                self.shape("rect", _SIX[(i + self.look) % 6], x0 + i * wide // 6, i * _H // 6, wide - i * wide // 6, _H // 6)

    def table(self, x0, y0, w0, h):
        rows = _cells(self.page["points"])
        word = [max((_lines_em(p) for r in rows for p in re.findall(r"[!-~]+", r[k])), default=0) for k in range(len(rows[0]))]   # 每一欄最長的英文單字
        long = [max(6, word[k] + 2.5 if word[k] <= 14 else 0, min(26, max(sum(2 if ord(c) > 255 else 1.1 for c in r[k]) / 2 for r in rows))) + 2.5 for k in range(len(rows[0]))]   # 多留一點：剛剛好的話，有一格會多換一行，那一列就比別列高
        cols = [int(w0 * x / sum(long)) for x in long]
        for size, even in [*((s, True) for s in range(20, 15, -1)), *((s, False) for s in range(20, 11, -1))]:   # 先找每一列能一樣高的字級，字小一點也沒關係；找不到才讓列高不同
            highs = [max(self.tall(c, w - 228600, size) for c, w in zip(r, cols)) + 164592 for r in rows]
            if (max(highs) * len(rows) if even else sum(highs)) <= h and (size == 12 or all(m > 14 or m * 1.08 * size * 12700 <= w - 228600 for m, w in zip(word, cols))):
                break
        else:
            self.over = True
        if max(highs) * len(rows) <= h:   # 放得下就每列一樣高
            highs = [min(max(highs) + 182880, h // len(rows))] * len(rows)
        self.boxes.append({"kind": "table", "rect": (x0, y0 + max(0, h - sum(highs)) // 3, sum(cols), sum(highs)), "rows": rows, "cols": cols, "highs": highs, "size": size, "fill": self.hue(0)})

    def pie(self, x0, y0, w0, h):
        k = w0 / _FULL   # 間距照寬度縮小
        rows, d, at = _values(self.page["points"]), min(h, 4114800, int(w0 * 0.42)), 270.0
        total, x, y = sum(v for _, _, v in rows), x0 + int(320040 * k), y0 + (h - d) // 2
        self.bind()
        for i, (_, _, v) in enumerate(rows):
            if v:
                self.shape("pie", _CHART[i], x, y, d, d, 25400, arc=(at % 360, 360 * v / total))
            at += 360 * v / total
        self.shape("ellipse", "bg", x + d * 0.29, y + d * 0.29, d * 0.42, d * 0.42)
        name, value, _ = max(rows, key=lambda r: r[2])
        self.text("text", x + d * 0.31, y + d * 0.37, d * 0.38, d * 0.14, [(value, False)], 32, 12, "ctr", ink="head", bold=True, align="ctr")
        self.text("text", x + d * 0.31, y + d * 0.52, d * 0.38, d * 0.1, [(name, False)], 16, 8, "ctr", ink="soft", align="ctr")
        self.bind(False)
        left, tail = x + d + int(594360 * k), int(1645920 * k)
        wide, step = x0 + w0 - left, min(822960, h // len(rows))
        room = wide - tail - int(640080 * k)
        ls = self.same([(t, room, step - 91440) for t, _, _ in rows] + [(v, tail, step - 91440) for _, v, _ in rows], 24, 12)
        for i, (t, v, _) in enumerate(rows):
            top = y0 + (h - step * len(rows)) // 2 + i * step
            self.shape("roundRect", _CHART[i], left, top + (step - 228600) // 2, 228600, 228600)
            self.text("text", left + 411480, top, room, step, [(t, False)], 0, 12, "ctr", ls)
            self.text("text", left + wide - tail, top, tail, step, [(v, False)], 0, 12, "ctr", ls, bold=True, align="r")
            if i:
                self.shape("rect", "line", left, top, wide, 12700)

    def bars(self, x0, y0, w0, h):
        rows, k = _values(self.page["points"]), w0 / _FULL
        most, step, name, tail = max(v for _, _, v in rows), min(868680, h // len(rows)), int(2743200 * k), max(int(1737360 * k), min(1280160, w0 // 4))
        part = most <= 100 and rows[0][1].rstrip().endswith(("%", "％"))   # 底色那一條看起來就是 100%：83% 不能畫成滿的
        track, most = not part or most >= 20, 100 if part and most >= 20 else most   # 全部都很小時照比例放大才看得出差別，就不畫底色
        y0, long = y0 + (h - step * len(rows)) // 3, w0 - name - tail - 182880
        ls, vs = self.same([(t, name - 182880, step - 91440) for t, _, _ in rows], 20, 12), self.same([(d, tail - 137160, min(step - 91440, 353060)) for _, d, _ in rows], 22, 12)   # 高度只給一行：數字和單位不要拆開
        for i, (t, d, v) in enumerate(rows):
            y, wide = y0 + i * step, max(27432, int(long * v / most))
            self.text("text", x0, y, name - 182880, step - 91440, [(t, False)], 0, 12, "ctr", ls)
            if track:
                self.shape("rect", "card", x0 + name, y + step * 0.2, long, step * 0.48)
            self.shape("rect", _CHART[i], x0 + name, y + step * 0.2, wide, step * 0.48)
            self.text("text", x0 + name + long + 182880, y, tail - 137160, step - 91440, [(d, False)], 0, 12, "ctr", vs, ink="head", bold=True)

    def designed(self):
        """AI 設計的整頁：位置是整張投影片的百分比。App 只管風格：顏色、圓角、字色、同樣用途的字一樣大。"""
        colors = ("card", *(f"card{i}" for i in range(6)), "accent", *_SIX)
        place = lambda e: (int(e["x"] * _W / 100), int(e["y"] * _H / 100), int(e["w"] * _W / 100), int(e["h"] * _H / 100))
        flat = [e for e in self.layout if _plain(e)]
        for e in flat:   # 底下的色塊先畫：不會蓋到字
            self.shape(e["shape"], colors[e["fill"]], *place(e))

        def words(e):
            """→ (要寫的字, 接在下面的說明, 用途)"""
            if e.get("title"):
                return self.page["title"], "", "title"
            if e.get("lead"):   # 顏色固定：每一頁都一樣才像同一份
                return self.page.get("lead", ""), "", "lead"
            if not e.get("point"):
                return e["text"], "", "text"
            t, d = self.heads[e["point"] - 1]
            return (t, "", "head") if e.get("part") == "head" else (d or t, "", "body") if e.get("part") == "body" else (t, d, "both" if d else "head")

        def inner(e):
            """字可以用的範圍：有底色的要留邊，圓形和菱形的角落放不了字。"""
            x, y, w, h = place(e)
            if e["fill"] is None:
                return x, y, w, h
            k = {"ellipse": 0.15, "diamond": 0.25, "chevron": 0.2}.get(e["shape"], 0)
            a, b = (int(w * k), int(h * k)) if k else (int(min(137160, w * 0.08)), int(min(91440, h * 0.08)))
            return x + a, y + b, w - 2 * a, h - 2 * b

        def under(e):
            """這個框的字是放在哪個底色上。"""
            return e["fill"] if e["fill"] is not None else next((s["fill"] for s in reversed(flat) if s["x"] <= e["x"] + e["w"] / 2 <= s["x"] + s["w"] and s["y"] <= e["y"] + e["h"] / 2 <= s["y"] + s["h"]), 0)
        fits, todo = {}, [(e, *words(e)) for e in self.layout if not _plain(e) and not e.get("image") and not e.get("chart") and not e.get("icon")]
        for e, t, d, use in todo:
            (_, _, w, h), big = inner(e), e["size"] or {"title": 32, "lead": 18, "head": 22, "both": 22, "text": 18, "body": 16}[use]
            small = {"title": 20, "head": 14, "both": 14}.get(use, 12)
            both = [(s, False) for s in t.split("\n") if s.strip()]
            most = max(big, {"lead": 18, "head": 24, "both": 24, "body": 18}.get(use, big))   # 框裡還有空間就放大到好讀，但短標題不能因此多一行
            got = next((a for a in range(most, small - 1, -1) if _tall(both, w, a) + self.tall(d, w, max(12, a * 3 // 4)) <= h and (a <= big or use == "body" or _lines(t, w * 0.95 / 12700 / a) == 1)), None)
            self.over |= got is None
            fits[use, big] = min(fits.get((use, big), 99), got or small)
        for e in self.layout:
            if e.get("image"):
                if self.img:
                    self.picture(*place(e))
            elif e.get("chart"):
                {"table": self.table, "pie": self.pie, "bars": self.bars}[e["chart"]](*place(e))
            elif e.get("icon"):
                x, y, w, h = place(e)
                d = min(w, h)
                x, y, k = x + (w - d) // 2, y + (h - d) // 2, 1
                if e["fill"] is not None:
                    self.bind()
                    self.shape(e["shape"] if e["shape"] != "rect" else "ellipse", colors[e["fill"]], x, y, d, d)
                    k = 0.5
                on = under(e)
                self.shape(ICONS[e["icon"]], "onaccent" if on == 7 else "by" + colors[on] if on > 7 else "accent" if e.get("color") == "accent" else "text", x + d * (1 - k) / 2, y + d * (1 - k) / 2, d * k, d * k)
                self.bind(False)
        for e, t, d, use in todo:
            size = fits[use, e["size"] or {"title": 32, "lead": 18, "head": 22, "both": 22, "text": 18, "body": 16}[use]]
            x, y, w, h = inner(e)
            on = under(e)
            ink = {"ink": "on" + colors[on]} if on > 6 else {"ink": {"accent": "head", "soft": "soft"}[e["color"]]} if e.get("color") else {"ink": "soft"} if use in ("lead", "body") else {}
            more = {"align": {"left": "l", "center": "ctr", "right": "r"}[e.get("align") or ("center" if e["fill"] is not None and use != "both" else "left")]}
            anchor = {"top": "t", "middle": "ctr", "bottom": "b"}[e.get("valign") or ("top" if use in ("body", "both") and e["fill"] is None else "middle")]
            if e["fill"] is not None:
                self.bind()
                self.shape(e["shape"], colors[e["fill"]], *place(e))
            if d:
                small = max(12, size * 3 // 4)
                a, b = self.tall(t, w, size), self.tall(d, w, small)
                y += {"t": 0, "ctr": max(0, h - a - b) // 2, "b": max(0, h - a - b)}[anchor]
                self.text("text", x, y, w, a, [(t, False)], 0, 14, size=size, bold=True, **ink, **more)
                self.text("text", x, y + a, w, b, [(d, False)], 0, 12, size=small, **{**({"ink": "soft"} if on < 7 else ink), **more})
            else:
                self.text("title" if use == "title" else "text", x, y, w, h, [(s, False) for s in t.split("\n") if s.strip()], 0, 12, anchor, size, bold=e["bold"] or use == "head", **ink, **more)
            self.bind(False)


def _slide(page, layout, img, icons=(), seed=0, look=0, kind=0):
    """→ (boxes, 放不下嗎)。check() 和 pptx() 共用，判斷才會一致。seed：第幾頁，只影響顏色的順序。
    look：這份簡報用哪一套封面。kind：卡片的畫法。"""
    s = _Slide(page, layout, img, icons, seed, look, kind)
    s.draw()
    if s.over and kind and layout == "cards":   # 這種畫法放不下：用原本的卡片
        return _slide(page, layout, img, icons, seed, look)
    return s.boxes, s.over


def _plain(e):
    """只有底色、裡面沒有東西的框（裝飾、卡片的底）。"""
    return not (e.get("text") or any(e.get(k) for k in ("title", "lead", "point", "icon", "image", "chart")))


def _cross(a, b, more=1):
    """兩個框重疊超過 more（百分比）。"""
    return min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"]) > more and min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"]) > more


def flaws(page, layout, strict=False):
    """AI 設計的這一頁有什麼問題：它看不到畫面，由 App 量。strict：連不夠好看的也算（還有機會重做時才用）。"""
    def name(e):
        return "標題" if e.get("title") else "lead" if e.get("lead") else f"第 {e['point']} 點" if e.get("point") else "圖" if e.get("image") else "圖表" if e.get("chart") else f"圖示「{e['icon']}」" if e.get("icon") else f"「{e['text'][:12]}」"

    def inside(e, s):
        k = {"ellipse": 0.12, "diamond": 0.22}.get(s["shape"], 0)
        a, b = s["w"] * k - 0.6, s["h"] * k - 0.6
        return e["x"] >= s["x"] + a and e["y"] >= s["y"] + b and e["x"] + e["w"] <= s["x"] + s["w"] - a and e["y"] + e["h"] <= s["y"] + s["h"] - b
    out, points = [], page.get("points") or []
    if any((e.get("point") or 0) > len(points) for e in layout):   # 修正意見讓重點變少了，原本的排版還指著已經不在的那一點
        return ["重點變少了，要重新排版"]
    real, flat = [e for e in layout if not _plain(e)], [e for e in layout if _plain(e)]
    if any(e.get("chart") for e in real):
        gone = []
    elif _cells(points):
        return ["這一頁的重點是表格，要用 {\"chart\": \"table\"}"]
    else:
        gone = [i for i, s in enumerate(points, 1) for got in [{e.get("part") or "all" for e in real if e.get("point") == i}] if "all" not in got and not (got >= {"head", "body"} or got and not _split(s)[1])]
    if gone:
        out.append(f"第 {'、'.join(map(str, gone))} 點沒有放完整（head 和 body 都要有，或不寫 part）")
    if page.get("lead") and not any(e.get("lead") for e in real):
        out.append("沒有放 lead")
    out += [f"{name(a)}跟{name(b)}疊在一起" for a, b in itertools.combinations(real, 2) if _cross(a, b)][:4]
    out += [f"{name(e)}一半在色塊裡、一半在外面（色塊在 x {s['x']}、y {s['y']}）" for e in real for s in flat if not e.get("image") and _cross(e, s) and not inside(e, s)][:4]
    out += [f"{name(e)}太靠邊：x 要在 3~97、y 要在 3~92 之間" for e in real if e["x"] < 3 or e["y"] < 3 or e["x"] + e["w"] > 97 or e["y"] + e["h"] > 92.5][:3]
    if not page.get("cover") and any(s["fill"] > 6 and _cross(s, {"x": 88, "y": 91, "w": 7, "h": 6}, 0) for s in flat):
        out.append("亮色的色塊蓋到右下角的頁碼（x 88~95、y 91~97）")
    out += [f"{name(e)}太小：圖至少寬 35、高 40，圖表至少寬 50、高 40" for e in real if e.get("image") and (e["w"] < 35 or e["h"] < 40) or e.get("chart") and (e["w"] < 50 or e["h"] < 40)]
    said = "".join("".join(x.split()) for x in (page["title"], page.get("lead", ""), page.get("text", ""), *points))
    out += [f"「{e['text'][:20]}」不是這一頁的內容，不可以自己加字" for e in real if e.get("text") and "".join(e["text"].split()) not in said and (len(e["text"]) > 6 or re.search(r"\d\d", e["text"]))][:3]
    boxes, over = _slide(page, layout, None)
    if strict and not over and not page.get("cover"):
        tiny = [b["paras"][0][0][:12] for b in boxes if b["kind"] == "text" and b["size"] < 14 and any(b["paras"][0][0] in x for x in points)] if not any(e.get("chart") for e in real) else []
        if tiny:
            out.append(f"字只有 12~13 級，太小（{'、'.join(f'「{x}」' for x in tiny[:3])}）：把框放大到放得下 14 級以上，或重新安排位置")
        ends, at = sorted([(e["y"], e["y"] + e["h"]) for e in layout] + [(92, 92)]), 0
        for a, b in ends:
            if a - at > 15:
                out.append(f"y {at:.0f}~{a:.0f} 整條空著：把內容放大、往外撐開，填滿整頁")
            at = max(at, b)
    if over:
        roomy = {"title": True, "x": 0, "y": 0, "w": 100, "h": 100, "size": None, "fill": None, "bold": False, "shape": "rect"}
        for e in real:   # 一個一個試（配一個一定放得下的標題），才說得出是哪一個
            if not e.get("image") and _slide(page, [e] if e.get("title") else [roomy, e], None)[1]:
                out.append(f"{name(e)}的框太小，字放不下（現在寬 {e['w']}、高 {e['h']}）")
    return out


def alike(a, b):
    """兩頁擺法幾乎一樣，只是換字。標題的位置本來就可以一樣，不算。"""
    a, b = [sorted((e["x"], e["y"], e["w"], e["h"]) for e in v if not _plain(e) and not e.get("title") and not e.get("lead")) for v in (a, b)]
    return len(a) == len(b) > 1 and all(abs(p - q) <= 4 for r, s in zip(a, b) for p, q in zip(r, s))


def image_high(layout):
    """圖要畫多高（寬是 1200），才剛好放滿留給它的位置。"""
    if isinstance(layout, list):
        w, h = next(((e["w"] * _W, e["h"] * _H) for e in layout if e.get("image")), (0, 0))
        return round(1200 * min(1.2, max(0.3, h / w)) / 10) * 10 if w and own(layout) else 850
    return 400 if layout == "image_full" else 850


def _cover(deck, design):
    return ({"title": deck["title"], "lead": deck["subtitle"], "points": [], "text": "", "cover": True}, design["cover"]) if design.get("cover") else ({"title": deck["title"], "text": deck["subtitle"]}, "cover")


def check(deck, design, images):
    out = []
    kinds = _kinds(design)
    if _slide(*_cover(deck, design), None, look=design["look"])[1]:
        out.append("封面：文字太多，最小字級也放不下")
    for i, (page, layout) in enumerate(zip(deck["pages"], design["pages"])):
        img = _png_size(images.get(i))
        free = layout if isinstance(layout, list) else []
        if own(layout):
            bad = flaws(page, layout)
            out += ([f"第 {i + 1} 頁的版面：{'；'.join(bad)}"] if bad else []) + ([] if img or not page["image"] else [f"第 {i + 1} 頁：缺少圖片"])
            continue
        if _slide(page, layout, img, design["icons"][i], i + 1, design["look"], kinds[i])[1]:
            out.append(f"第 {i + 1} 頁：" + ("版面的框太小，字放不下" if free else "文字太多，最小字級也放不下"))
        words = [e for e in free if e.get("text") or e.get("image")]
        if any(min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"]) > 1 and min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"]) > 1
               for a, b in itertools.combinations(words, 2)):
            out.append(f"第 {i + 1} 頁：版面的框疊在一起，字會看不清楚")
        if (layout in _IMAGE_LAYOUTS or any(e.get("image") for e in free)) and not img:
            out.append(f"第 {i + 1} 頁：缺少圖片")
    return out


# ---------- OOXML 共用 ----------

_NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
_NS_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_PML = "application/vnd.openxmlformats-officedocument.presentationml."
_WML = "application/vnd.openxmlformats-officedocument.wordprocessingml."
_PKG = "http://schemas.openxmlformats.org/package/2006/"


def _q(s):
    return escape(s, {'"': "&quot;"})


def _rels(items):
    """items = [(類型, 目標)]，依序編成 rId1、rId2…"""
    return f'<Relationships xmlns="{_PKG}relationships">' + "".join(
        f'<Relationship Id="rId{n}" Type="{_NS_R}/{t}" Target="{target}"/>' for n, (t, target) in enumerate(items, 1)) + "</Relationships>"


def _package(path, main, parts, types, title):
    core = "application/vnd.openxmlformats-package.core-properties+xml"
    parts["docProps/core.xml"] = (f'<cp:coreProperties xmlns:cp="{_PKG}metadata/core-properties" '
                                  f'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{_q(title)}</dc:title></cp:coreProperties>')
    parts["docProps/app.xml"] = ('<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
                                 "<Application>AI</Application></Properties>")
    types = {**types, "docProps/core.xml": core,
             "docProps/app.xml": "application/vnd.openxmlformats-officedocument.extended-properties+xml"}
    parts["_rels/.rels"] = _rels([("officeDocument", main), ("extended-properties", "docProps/app.xml")]).replace(
        "</Relationships>", f'<Relationship Id="rId3" Type="{_PKG}relationships/metadata/core-properties" '
        'Target="docProps/core.xml"/></Relationships>')
    parts["[Content_Types].xml"] = (
        f'<Types xmlns="{_PKG}content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>'
        + "".join(f'<Override PartName="/{n}" ContentType="{t}"/>' for n, t in types.items()) + "</Types>")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in parts.items():
            z.writestr(name, data if isinstance(data, bytes) else '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' + data)


def _read(p):
    with open(p, "rb") as f:
        return f.read()


# ---------- PPTX ----------

_EMPTY_TREE = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
_ROOT = f'xmlns:a="{_NS_A}" xmlns:r="{_NS_R}" xmlns:p="{_NS_P}"'


def _xfrm(rect):
    x, y, w, h = rect
    return f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'


def _sp(n, box, color, bullet_color, font):
    title, size = box["kind"] == "title", box["size"]
    paras = ""
    for s, bullet in box["paras"]:
        attrs = f' marL="{size * 12700}" indent="-{size * 12700}"' if bullet else ' marL="0" indent="0"'
        bu = f'<a:buClr><a:srgbClr val="{bullet_color}"/></a:buClr><a:buChar char="•"/>' if bullet else "<a:buNone/>"
        rpr = (f'lang="zh-TW" sz="{size * 100}"{' b="1"' if title or box.get("bold") else ''} dirty="0"><a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
               f'<a:latin typeface="{font}"/><a:ea typeface="{font}"/>')
        t, d = _split(s) if box.get("lead") else (s, "")
        runs = [(s, rpr)] if not d else [(s[:len(s) - len(d)], rpr.replace(' dirty=', ' b="1" dirty=').replace(f'"{color}"', f'"{bullet_color}"')), (d, rpr)]
        paras += (f'<a:p><a:pPr{attrs} algn="{"r" if box["kind"] == "num" else box.get("align", "l")}"><a:lnSpc><a:spcPct val="100000"/></a:lnSpc>'
                  f'<a:spcBef><a:spcPts val="{size * 50}"/></a:spcBef>{bu}</a:pPr>'
                  + ("".join(f"<a:r><a:rPr {r}</a:rPr><a:t>{_q(t)}</a:t></a:r>" for t, r in runs) if s else f"<a:endParaRPr {rpr}</a:endParaRPr>") + "</a:p>")
    name = f'{"標題" if title else "文字"} {n}'
    nv = '<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="title"/></p:nvPr>' if title else '<p:cNvSpPr txBox="1"/><p:nvPr/>'
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{n}" name="{name}"/>{nv}</p:nvSpPr><p:spPr>{_xfrm(box["rect"])}'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr><p:txBody>'
            f'<a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="{box["anchor"]}"><a:noAutofit/></a:bodyPr>'
            f"<a:lstStyle/>{paras or '<a:p/>'}</p:txBody></p:sp>")


def _shape(n, box, color, edge):
    w, h = box["rect"][2:]
    adj = f'<a:gd name="adj" fmla="val {min(50000, 114300 * 100000 // min(w, h))}"/>' if box["geom"] == "roundRect" else ""
    if box.get("arc"):   # 圓餅圖的一塊：從哪個角度開始、佔幾度
        a, k = box["arc"]
        adj = f'<a:gd name="adj1" fmla="val {int(a * 60000)}"/><a:gd name="adj2" fmla="val {int((a + min(k, 359.99)) % 360 * 60000)}"/>'
    line = f'<a:ln w="{box["line"]}"><a:solidFill><a:srgbClr val="{edge}"/></a:solidFill></a:ln>' if box["line"] else "<a:ln><a:noFill/></a:ln>"
    geom = f'<a:prstGeom prst="{box["geom"]}"><a:avLst>{adj}</a:avLst></a:prstGeom>'
    if box["geom"] in _PATHS:
        path = re.sub(r"([ML]) (\d+) (\d+)", lambda m: '<a:{0}><a:pt x="{1}" y="{2}"/></a:{0}>'.format("moveTo" if m[1] == "M" else "lnTo", m[2], m[3]), _PATHS[box["geom"]])
        path = re.sub(r"A (\d+) (\d+) (-?\d+)", lambda m: f'<a:arcTo wR="{m[1]}" hR="{m[1]}" stAng="{int(m[2]) * 60000}" swAng="{int(m[3]) * 60000}"/>', path)
        geom = ('<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect l="0" t="0" r="r" b="b"/><a:pathLst><a:path w="100" h="100">'
                f'{path.replace("Z", "<a:close/>")}</a:path></a:pathLst></a:custGeom>')
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{n}" name="圖形 {n}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr>{_xfrm(box["rect"])}'
            f'{geom}<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>{line}</p:spPr></p:sp>')


def _table(n, box, fills, ink, font):
    """PowerPoint 自己的表格，使用者可以直接改。"""
    def cell(s, r, k):
        fill, c = (box["fill"], _on(box["fill"])) if not r else (fills["card" if r % 2 else "bg"], ink)
        t = (f'<a:rPr lang="zh-TW" sz="{box["size"] * 100}"{"" if r and k else ' b="1"'} dirty="0"><a:solidFill><a:srgbClr val="{c}"/></a:solidFill>'
             f'<a:latin typeface="{font}"/><a:ea typeface="{font}"/></a:rPr>')
        body = f"<a:r>{t}<a:t>{_q(s)}</a:t></a:r>" if s else ""
        return (f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/><a:p>{body}</a:p></a:txBody><a:tcPr marL="114300" marR="114300" marT="45720" marB="45720" anchor="ctr">'
                + "".join(f'<a:{e} w="0"><a:noFill/></a:{e}>' for e in ("lnL", "lnR", "lnT", "lnB")) + f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill></a:tcPr></a:tc>')
    x, y, w, h = box["rect"]
    rows = "".join(f'<a:tr h="{high}">{"".join(cell(s, r, k) for k, s in enumerate(row))}</a:tr>' for r, (row, high) in enumerate(zip(box["rows"], box["highs"])))
    return (f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{n}" name="表格 {n}"/><p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
            f'<p:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></p:xfrm><a:graphic><a:graphicData uri="{_NS_A.replace("main", "table")}"><a:tbl><a:tblPr firstRow="1" bandRow="1"/>'
            f'<a:tblGrid>{"".join(f'<a:gridCol w="{c}"/>' for c in box["cols"])}</a:tblGrid>{rows}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>')


def _fills(design):
    """版面裡用名稱寫的底色 → 真正的顏色。"""
    bg, mute = design["bg"], _mix(design["text"], design["bg"], 0.6) if design.get("six") else _MUTE
    return {"accent": design["accent"], "bg": bg, "card": _mix(mute, bg, 0.14), "line": _mix(mute, bg, 0.4), **{f"card{i}": _mix(c, bg, 0.3) for i, c in enumerate(design.get("six") or _SIX)}}


def _group(n, boxes, shapes):
    """同一張卡片包成群組：使用者要搬時整張一起動。"""
    x, y = (min(b["rect"][i] for b in boxes) for i in (0, 1))
    w, h = (max(b["rect"][i] + b["rect"][i + 2] for b in boxes) - v for i, v in ((0, x), (1, y)))
    return (f'<p:grpSp><p:nvGrpSpPr><p:cNvPr id="{n}" name="卡片 {n}"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr>'
            f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/><a:chOff x="{x}" y="{y}"/><a:chExt cx="{w}" cy="{h}"/></a:xfrm>'
            f'</p:grpSpPr>{shapes}</p:grpSp>')


def _theme(design, font):
    six = design.get("six") or _SIX
    colors = dict(dk1=design["text"], lt1=design["bg"], dk2="1F2933", lt2="F2F2F2", accent1=design["accent"],
                  **{f"accent{i}": c for i, c in enumerate((six[0], *six[2:]), 2)}, hlink=design["accent"], folHlink=_MUTE)
    fonts = f'<a:latin typeface="{font}"/><a:ea typeface="{font}"/><a:cs typeface=""/><a:font script="Hant" typeface="{font}"/>'
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    return (f'<a:theme xmlns:a="{_NS_A}" name="deck"><a:themeElements><a:clrScheme name="deck">'
            + "".join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k, v in colors.items())
            + f'</a:clrScheme><a:fontScheme name="deck"><a:majorFont>{fonts}</a:majorFont><a:minorFont>{fonts}</a:minorFont></a:fontScheme>'
            f'<a:fmtScheme name="deck"><a:fillStyleLst>{fill * 3}</a:fillStyleLst><a:lnStyleLst>'
            + "".join(f'<a:ln w="{w}">{fill}</a:ln>' for w in (6350, 12700, 19050))
            + f'</a:lnStyleLst><a:effectStyleLst>{"<a:effectStyle><a:effectLst/></a:effectStyle>" * 3}</a:effectStyleLst>'
            f"<a:bgFillStyleLst>{fill * 3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>")


def _master(tag, extra_attrs, tail):
    """母片和版面配置的佔位框一樣。"""
    ph = "".join(
        f'<p:sp><p:nvSpPr><p:cNvPr id="{n}" name="{kind}"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
        f'<p:nvPr><p:ph type="{kind}"{idx}/></p:nvPr></p:nvSpPr><p:spPr>{_xfrm(rect)}</p:spPr>'
        '<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="zh-TW"/></a:p></p:txBody></p:sp>'
        for n, kind, idx, rect in ((2, "title", "", (_M, 457200, _FULL, 1005840)), (3, "body", ' idx="1"', (_M, _TOP, _FULL, _BOTTOM - _TOP))))
    return f"<p:{tag} {_ROOT}{extra_attrs}><p:cSld><p:spTree>{_EMPTY_TREE}{ph}</p:spTree></p:cSld>{tail}</p:{tag}>"


def _notes(tag, body, tail):
    """備忘稿（簡報者自己看的講稿）和它的母片。"""
    ph = "".join(f'<p:sp><p:nvSpPr><p:cNvPr id="{n}" name="{name}"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="{kind}" idx="{n - 1}"/></p:nvPr>'
                 f"</p:nvSpPr><p:spPr>{_xfrm(rect)}{'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'}</p:spPr>{text}</p:sp>"
                 for n, name, kind, rect, text in ((2, "投影片", "sldImg", (685800, 1143000, 5486400, 3086100), ""),
                                                   (3, "講稿", "body", (685800, 4400550, 5486400, 3600450), f"<p:txBody><a:bodyPr/><a:lstStyle/>{body}</p:txBody>")))
    return f"<p:{tag} {_ROOT}><p:cSld><p:spTree>{_EMPTY_TREE}{ph}</p:spTree></p:cSld>{tail}</p:{tag}>"


def pptx(path, deck, design, images):
    font = FONTS[design["font"]]
    slides = [(*_cover(deck, design), None, 0)] + [(p, l, images.get(i), i + 1) for i, (p, l) in enumerate(zip(deck["pages"], design["pages"]))]
    parts, types, kinds = {"ppt/media/art.png": _read(_ART)}, {}, [0] + _kinds(design)

    def part(name, kind, data):
        parts[name], types[name] = data, kind

    for n, (page, layout, image, number) in enumerate(slides, 1):
        size = _png_size(image)
        boxes = _slide(page, layout, size, design["icons"][number - 1] if number else (), number, design["look"], kinds[number])[0]
        bg, ink, accent = design["bg"], design["text"], design["accent"]
        fills = _fills(design)
        under = [c for k, c in fills.items() if k not in ("accent", "line")]
        head = accent if min(_contrast(accent, c) for c in under) >= 4.5 else ink
        soft = _mix(ink, bg, 0.8)
        soft = soft if min(_contrast(soft, c) for c in under) >= 4.5 else ink
        real = {**dict(zip(_SIX, design.get("six") or _SIX)), **fills, "head": head, "soft": soft, "text": ink}

        def tone(c):
            """版面裡寫的顏色 → 真正的顏色。on…：放在那個底色上要看得清楚；by…：先用這份的字色，看不清楚才換。"""
            if c[:2] not in ("on", "by"):
                return real.get(c, c)
            return ink if c[:2] == "by" and _contrast(ink, tone(c[2:])) >= 2.5 else _on(tone(c[2:]))
        boxes = [{**b, "geom": "rect"} if b.get("geom") == "roundRect" and design.get("corner") else b for b in boxes if not (b.get("strip") and design.get("strip") is False)]
        if number and layout != "section":
            boxes.append({"kind": "num", "rect": (_W - _M - 685800, 6309360, 685800, 320040),
                          "paras": [(str(number), False)], "size": 12, "anchor": "t"})
        drawn, rels = [], [("slideLayout", "../slideLayouts/slideLayout1.xml")]
        for sid, box in enumerate(boxes, 2):
            if box["kind"] == "shape":
                drawn.append(_shape(sid, box, tone(box["fill"]), bg))
                continue
            if box["kind"] == "table":
                drawn.append(_table(sid, {**box, "fill": tone(box["fill"])}, fills, ink, font))
                continue
            if box["kind"] not in ("image", "art"):
                drawn.append(_sp(sid, box, tone(box.get("ink", ink)), head, font))
                continue
            art = box["kind"] == "art"
            if not art:
                parts[f"ppt/media/image{n}.png"] = _read(image)
            rels.append(("image", "../media/art.png" if art else f"../media/image{n}.png"))
            drawn.append(f'<p:pic><p:nvPicPr><p:cNvPr id="{sid}" name="{"裝飾" if art else "圖片"} {sid}" descr="{"" if art else _q(page["image"])}"/><p:cNvPicPr>'
                       f'<a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="rId{len(rels)}"/>'
                       f'<a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr>{_xfrm(box["rect"])}'
                       '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>')
        shapes = ""
        for card, run in itertools.groupby(zip(boxes, drawn), key=lambda x: x[0].get("group")):
            run = list(run)
            xml = "".join(x for _, x in run)
            shapes += _group(1000 + card, [b for b, _ in run], xml) if card is not None else xml
        part(f"ppt/slides/slide{n}.xml", _PML + "slide+xml",
             f'<p:sld {_ROOT}><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="{bg}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
             f"<p:spTree>{_EMPTY_TREE}{shapes}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>")
        said = "".join(f'<a:p><a:r><a:rPr lang="zh-TW"/><a:t>{_q(s.strip())}</a:t></a:r></a:p>' for s in (page["text"] if number else deck.get("talk") or "").split("\n") if s.strip())
        if said:
            part(f"ppt/notesSlides/notesSlide{n}.xml", _PML + "notesSlide+xml", _notes("notes", said, "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>"))
            parts[f"ppt/notesSlides/_rels/notesSlide{n}.xml.rels"] = _rels([("notesMaster", "../notesMasters/notesMaster1.xml"), ("slide", f"../slides/slide{n}.xml")])
            rels.append(("notesSlide", f"../notesSlides/notesSlide{n}.xml"))
        parts[f"ppt/slides/_rels/slide{n}.xml.rels"] = _rels(rels)

    part("ppt/presentation.xml", _PML + "presentation.main+xml",
         f'<p:presentation {_ROOT}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:notesMasterIdLst><p:notesMasterId r:id="rId{len(slides) + 3}"/></p:notesMasterIdLst><p:sldIdLst>'
         + "".join(f'<p:sldId id="{255 + n}" r:id="rId{n + 2}"/>' for n in range(1, len(slides) + 1))
         + f'</p:sldIdLst><p:sldSz cx="{_W}" cy="{_H}"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
    parts["ppt/_rels/presentation.xml.rels"] = _rels(
        [("slideMaster", "slideMasters/slideMaster1.xml"), ("theme", "theme/theme1.xml")]
        + [("slide", f"slides/slide{n}.xml") for n in range(1, len(slides) + 1)] + [("notesMaster", "notesMasters/notesMaster1.xml")])
    maps = " ".join(f'{a}="{b}"' for a, b in (("bg1", "lt1"), ("tx1", "dk1"), ("bg2", "lt2"), ("tx2", "dk2"), *((x, x) for x in ("accent1", "accent2", "accent3", "accent4", "accent5", "accent6", "hlink", "folHlink"))))
    part("ppt/notesMasters/notesMaster1.xml", _PML + "notesMaster+xml", _notes("notesMaster", '<a:p><a:endParaRPr lang="zh-TW"/></a:p>', f"<p:clrMap {maps}/>"))
    parts["ppt/notesMasters/_rels/notesMaster1.xml.rels"] = _rels([("theme", "../theme/theme2.xml")])
    part("ppt/theme/theme2.xml", "application/vnd.openxmlformats-officedocument.theme+xml", _theme({**design, "bg": "FFFFFF", "text": "1A1A1A"}, font))   # 備忘稿是白紙黑字
    styles = "".join(f'<p:{k}Style><a:lvl1pPr><a:defRPr sz="{s}"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill>'
                     f'<a:latin typeface="+m{f}-lt"/><a:ea typeface="+m{f}-ea"/></a:defRPr></a:lvl1pPr></p:{k}Style>'
                     for k, s, f in (("title", 3200, "j"), ("body", 2400, "n"), ("other", 1800, "n")))
    part("ppt/slideMasters/slideMaster1.xml", _PML + "slideMaster+xml", _master(
        "sldMaster", "", '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" '
        'accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/><p:sldLayoutIdLst>'
        f'<p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst><p:txStyles>{styles}</p:txStyles>'))
    parts["ppt/slideMasters/_rels/slideMaster1.xml.rels"] = _rels(
        [("slideLayout", "../slideLayouts/slideLayout1.xml"), ("theme", "../theme/theme1.xml")])
    part("ppt/slideLayouts/slideLayout1.xml", _PML + "slideLayout+xml", _master(
        "sldLayout", ' type="obj" preserve="1"', "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>"))
    parts["ppt/slideLayouts/_rels/slideLayout1.xml.rels"] = _rels([("slideMaster", "../slideMasters/slideMaster1.xml")])
    part("ppt/theme/theme1.xml", "application/vnd.openxmlformats-officedocument.theme+xml", _theme(design, font))
    _package(path, "ppt/presentation.xml", parts, types, deck["title"])


# ---------- DOCX ----------

def _wp(text, style="", ppr=""):
    ppr = (f'<w:pStyle w:val="{style}"/>' if style else "") + ppr
    return f'<w:p><w:pPr>{ppr}</w:pPr><w:r><w:t xml:space="preserve">{_q(text)}</w:t></w:r></w:p>'


def _drawing(n, size, descr, bg):
    k = min(5486400 / size[0], 4114800 / size[1])
    fill = f'<a:solidFill><a:srgbClr val="{bg}"/></a:solidFill>'
    ext = f'cx="{int(size[0] * k)}" cy="{int(size[1] * k)}"'
    pic = "http://schemas.openxmlformats.org/drawingml/2006/picture"
    return (f'<w:p><w:pPr><w:keepNext/><w:jc w:val="center"/></w:pPr><w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
            f'<wp:extent {ext}/><wp:docPr id="{n}" name="圖片 {n}" descr="{_q(descr)}"/><a:graphic><a:graphicData uri="{pic}">'
            f'<pic:pic xmlns:pic="{pic}"><pic:nvPicPr><pic:cNvPr id="{n}" name="image{n}.png"/><pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="img{n}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm>'
            f'<a:off x="0" y="0"/><a:ext {ext}/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{fill}<a:ln w="152400">{fill}</a:ln></pic:spPr></pic:pic>'
            "</a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>")


def word_pages(deck, images, font="正黑體"):
    """docx() 做出來大約幾頁。照同一份樣式把每一段的高度加起來（單位：點），用真的 Word 對過。改了樣式這裡也要改。"""
    tall = 2.16 if font == "正黑體" else 1.63   # Word 裡一行的高度是字級的幾倍
    para = lambda s, size=11, gap=7, wide=451: -(-_lines_em(s) * size // wide) * size * tall + gap
    high = para(deck["title"], 26, 6) + (para(deck["subtitle"], 14, 18) if deck["subtitle"] else 0)
    for i, page in enumerate(deck["pages"]):
        high += (para(page["title"], 16, 26) if page["title"] else 0) + sum(para(s.strip()) for s in page["text"].split("\n") if s.strip())
        rows = _cells(page["points"])
        high += sum(max(para(c, wide=451 / len(r) - 11) for c in r) for r in rows) if rows else sum(para(s, gap=4, wide=415) for s in page["points"])
        size = _png_size(images.get(i))
        if size:
            high += min(432 / size[0], 324 / size[1]) * size[1] + 17 + (para(page["image"], 9) if page["image"] else 0)
    return max(1, high * 1.08 / 698)   # 分頁時頁尾會空一點


def docx(path, deck, design, images):
    font = FONTS[design["font"]]
    color = _HEADING if design["accent"] == _MARK else design["accent"]   # 使用者指定過顏色才用指定的
    while _contrast(color, "FFFFFF") < 4.5:
        color = "".join(f"{int(int(color[i:i + 2], 16) * 0.9):02X}" for i in (0, 2, 4))
    root = f'xmlns:w="{_NS_W}" xmlns:r="{_NS_R}"'
    fonts = f'<w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:eastAsia="{font}" w:cs="{font}"/>'
    body = _wp(deck["title"], "Title") + (_wp(deck["subtitle"], "Subtitle") if deck["subtitle"] else "")
    parts, rels = {}, [("styles", "styles.xml"), ("numbering", "numbering.xml"), ("settings", "settings.xml"), ("footer", "footer1.xml")]
    images_rels = ""
    for i, page in enumerate(deck["pages"]):
        if page["title"]:
            body += _wp(page["title"], "Heading1")
        body += "".join(_wp(s.strip()) for s in page["text"].split("\n") if s.strip())
        rows = _cells(page["points"])
        if rows:
            edge = "".join(f'<w:{e} w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>' for e in ("top", "left", "bottom", "right", "insideH", "insideV"))
            wide = 9026 // len(rows[0])
            body += (f'<w:tbl><w:tblPr><w:tblW w:w="{wide * len(rows[0])}" w:type="dxa"/><w:tblBorders>{edge}</w:tblBorders></w:tblPr><w:tblGrid>{f'<w:gridCol w:w="{wide}"/>' * len(rows[0])}</w:tblGrid>'
                     + "".join("<w:tr>" + "".join(f'<w:tc><w:tcPr><w:tcW w:w="{wide}" w:type="dxa"/>{"" if r else '<w:shd w:val="clear" w:color="auto" w:fill="F2F2F2"/>'}</w:tcPr>{_wp(c)}</w:tc>' for c in row) + "</w:tr>" for r, row in enumerate(rows)) + "</w:tbl><w:p/>")
        body += "" if rows else "".join(_wp(s, "ListBullet", '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>') for s in page["points"])
        size = _png_size(images.get(i))
        if size:
            n = i + 1
            parts[f"word/media/image{n}.png"] = _read(images[i])
            images_rels += f'<Relationship Id="img{n}" Type="{_NS_R}/image" Target="media/image{n}.png"/>'
            body += _drawing(n, size, page["image"], design["bg"]) + (_wp(page["image"], "Caption") if page["image"] else "")

    parts["word/document.xml"] = (
        f'<w:document {root} xmlns:a="{_NS_A}" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">'
        f'<w:body>{body}<w:sectPr><w:footerReference w:type="default" r:id="rId4"/><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="708" w:footer="708" w:gutter="0"/>'
        "</w:sectPr></w:body></w:document>")
    parts["word/_rels/document.xml.rels"] = _rels(rels).replace("</Relationships>", images_rels + "</Relationships>")

    def style(sid, name, ppr, rpr):
        base = "" if sid == "Normal" else '<w:basedOn w:val="Normal"/><w:next w:val="Normal"/>'
        default = ' w:default="1"' if sid == "Normal" else ""
        return (f'<w:style w:type="paragraph"{default} w:styleId="{sid}"><w:name w:val="{name}"/>{base}<w:qFormat/>'
                f"<w:pPr>{ppr}</w:pPr><w:rPr>{rpr}</w:rPr></w:style>")

    def look(size, c, bold=""):
        return f'{bold}<w:color w:val="{c}"/><w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'

    parts["word/styles.xml"] = (
        f'<w:styles {root}><w:docDefaults><w:rPrDefault><w:rPr>{fonts}'
        '<w:sz w:val="22"/><w:szCs w:val="22"/><w:lang w:val="en-US" w:eastAsia="zh-TW"/></w:rPr></w:rPrDefault>'
        '<w:pPrDefault><w:pPr><w:spacing w:after="140" w:line="300" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
        + style("Normal", "Normal", "", fonts)   # Word 不看 docDefaults 的中文字型，要寫在樣式裡
        + style("Title", "Title", '<w:spacing w:after="120"/>', look(52, color, "<w:b/>"))
        + style("Subtitle", "Subtitle", '<w:spacing w:after="360"/>', look(28, "595959"))
        + style("Heading1", "heading 1", '<w:keepNext/><w:spacing w:before="360" w:after="160"/><w:outlineLvl w:val="0"/>',
                look(32, color, "<w:b/>"))
        + style("ListBullet", "List Bullet", '<w:spacing w:after="80"/>', "")
        + style("Caption", "caption", '<w:jc w:val="center"/>', look(18, "595959"))
        + "</w:styles>")
    parts["word/numbering.xml"] = (
        f'<w:numbering {root}><w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/>'
        '<w:lvlText w:val="•"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr></w:lvl></w:abstractNum>'
        '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>')
    parts["word/settings.xml"] = (
        f'<w:settings {root}><w:defaultTabStop w:val="720"/><w:characterSpacingControl w:val="compressPunctuation"/>'
        '<w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat></w:settings>')
    parts["word/footer1.xml"] = (f'<w:ftr {root}><w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:fldSimple w:instr=" PAGE ">'
                                 "<w:r><w:t>1</w:t></w:r></w:fldSimple></w:p></w:ftr>")
    types = {"word/document.xml": _WML + "document.main+xml", **{f"word/{n}.xml": _WML + f"{k}+xml" for n, k in (
        ("styles", "styles"), ("numbering", "numbering"), ("settings", "settings"), ("footer1", "footer"))}}
    _package(path, "word/document.xml", parts, types, deck["title"])
