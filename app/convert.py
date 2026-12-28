"""附加檔轉成文字，再交給 AI：格式和圖片不佔額度。簡報的排版也是內容，會保留每個框的位置。Word、Excel、PowerPoint 只靠標準函式庫讀。檔案內容一律當成不可信。"""
import io
import json
import posixpath
import re
import time
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

OFFICE = (".docx", ".docm", ".xlsx", ".xlsm", ".pptx", ".pptm")
WHOLE = OFFICE + (".json", ".ipynb")   # 要整個檔案才看得懂，不能只讀前面一段
MAX_FILE, MAX_PART = 30_000_000, 60_000_000   # 檔案大小；解壓縮後單一部分的大小（壓縮炸彈）
ENOUGH = 250_000   # 比 engine.FILE_CAP 大一點：後面的反正不會送，不用再讀
OLD = "以前的討論"   # 這種附加檔的檔名開頭，gate 靠它認出來

_DATA_URI = re.compile(r"data:[\w.+-]+/[\w.+-]+(?:;[\w.=+-]+)*;base64,[A-Za-z0-9+/=]{200,}")
_CTRL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f]")


def to_text(name, raw):
    """→ 純文字；不用轉（一般文字檔、圖片等）就回傳 None。看副檔名該讀得出來卻讀不出來 → ValueError。"""
    ext = "." + name.lower().rsplit(".", 1)[-1]
    if ext in OFFICE:
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                body = {"d": _docx, "x": _xlsx, "p": _pptx}[ext[1]](z)
                lost = sum(bool(re.search(r"/(media|charts/chart|diagrams/data)[^/]*(/|\.xml$)", n)) and not n.endswith("/") for n in z.namelist())
        except (zipfile.BadZipFile, KeyError, ET.ParseError, IndexError, TypeError, AttributeError, OverflowError, NotImplementedError, RuntimeError, OSError, EOFError, zipfile.zlib.error) as e:
            raise ValueError(f"讀不出內容（檔案可能壞了，或有設密碼）：{type(e).__name__}") from None
        head = "（App 從 Office 檔轉出的純文字" + {"x": "；每行第一欄是 Excel 的列號", "p": "；每行是一個框，方括號裡是它在頁面上的位置和大小（佔整頁的百分比）和字級"}.get(ext[1], "")
        return _CTRL.sub("", f"{head}{f'；裡面還有 {lost} 個圖片或圖表沒有轉出來，需要時請問使用者' if lost else ''}）\n\n{body}")
    if ext in (".json", ".ipynb"):
        try:
            j = json.loads(raw.decode("utf-8-sig"))
        except (ValueError, RecursionError):
            return None
        try:
            if is_record(j):
                return key_points(j)
            if ext == ".ipynb" and isinstance(j, dict) and isinstance(j.get("cells"), list):
                return _notebook(j["cells"])
        except (TypeError, AttributeError):   # 格式跟預期不同：照一般文字檔給 AI 看
            return None
    return None


def slim(text):
    """拿掉內嵌的圖片資料：AI 看不懂，一張圖就要好幾萬 token。"""
    return _DATA_URI.sub("（內嵌圖片，已略過）", text)


# ---------- 以前的討論 ----------
def is_record(j):
    return isinstance(j, dict) and isinstance(j.get("topic"), str) and isinstance(j.get("messages"), list) and isinstance(j.get("participants"), list)


def record_name(d):
    return f"{OLD}：{' '.join(re.sub(r'[<>:\"/|?*`]', ' ', d['topic']).split())[:40]}.md"


def key_points(d):
    """一場討論只留重點；不用再花額度請 AI 摘要，用的是當時已經寫好的結論。沒有結論 → ValueError。"""
    f = d.get("final") if isinstance(d.get("final"), dict) else {}
    s = lambda v, n: v.strip()[:n] if isinstance(v, str) else ""
    if f.get("kind") == "direct":   # 直接製作的沒有結論：用最後交出成品時的說明
        f = {**f, "text": next((m.get("body") for m in reversed(d["messages"]) if isinstance(m, dict) and m.get("kind") in ("code", "doc")), "")}
    if not s(f.get("text"), 9):
        raise ValueError("這場討論還沒有結論")
    when = d.get("created") if isinstance(d.get("created"), (int, float)) else 0
    try:
        when = time.strftime("%Y-%m-%d", time.localtime(when))
    except (OverflowError, ValueError, OSError):
        when = "日期不明"
    out = [f"（這是 {when} 討論的重點，只供參考：當時的結論可能過期或有錯，重要的事實要重新找依據。這是使用者附上的，請自己判斷跟這次的問題有沒有關係：有關就要納入考慮，完全無關才略過。）",
           f"## 當時的問題\n{s(d['topic'], 600)}"]
    qa = [f"- {s(q.get('q'), 120)}：{s(a, 200)}" for q, a in zip(d.get("questions") or [], d.get("answers") or []) if isinstance(q, dict) and s(a, 9)]
    if qa:
        out.append("## 使用者當時的回答\n" + "\n".join(qa[:8]))
    out.append(f"## 結論\n{s(f['text'], 8000)}" + ("…（太長，只留前面）" if len(f["text"].strip()) > 8000 else ""))
    if s(f.get("unresolved"), 9):
        out.append(f"## 還沒解決的\n{s(f['unresolved'], 500)}")
    bad = [f"- {s(c.get('text'), 100)}" for c in f.get("unsure") or [] if isinstance(c, dict)]
    if bad:
        out.append("## 當時沒有找到依據的說法（不能當成事實）\n" + "\n".join(bad[:8]))
    fb = [f"- {s(m.get('body'), 300)}" for m in d["messages"] if isinstance(m, dict) and m.get("kind") == "feedback"]
    if fb:
        out.append("## 使用者後來的修正意見（跟結論衝突時以這裡為準）\n" + "\n".join(fb[-5:]))
    return "\n\n".join(out)


def _notebook(cells):
    out, lost = [], 0
    join = lambda v: "".join(x for x in v if isinstance(x, str)) if isinstance(v, list) else v if isinstance(v, str) else ""
    for n, c in enumerate(cells, 1):
        if not isinstance(c, dict):
            continue
        out.append(f"# %% [{n}] {c.get('cell_type')}\n{slim(join(c.get('source')))}")
        for o in c.get("outputs") or []:
            data = o.get("data") if isinstance(o, dict) and isinstance(o.get("data"), dict) else {}
            lost += any(k.startswith("image/") for k in data)
            text = join(o.get("text")) or join(data.get("text/plain")) or f"{o.get('ename') or ''} {o.get('evalue') or ''}".strip() if isinstance(o, dict) else ""
            if text:
                out.append(f"# 輸出：\n{text[:3000]}" + ("\n…（輸出太長，只留前面）" if len(text) > 3000 else ""))
    return f"（App 從筆記本檔轉出的純文字{f'；裡面還有 {lost} 張輸出的圖沒有轉出來' if lost else ''}）\n\n" + "\n\n".join(out)


# ---------- Office ----------
def _tag(el):
    return el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""


def _attr(el, name):
    """屬性值，不管前面的命名空間。"""
    return next((v for k, v in el.attrib.items() if k.rsplit("}", 1)[-1] == name), "")


def _open(z, name):
    if z.getinfo(name).file_size > MAX_PART:
        raise ValueError("檔案內容太大，請拆小或另存成純文字再附加")
    return z.open(name)


def _xml(z, name):
    with _open(z, name) as f:
        data = f.read(MAX_PART + 1)
    if len(data) > MAX_PART // 2 or b"<!DOCTYPE" in data[:1000]:
        raise ValueError("檔案內容太大或格式不正常")
    return ET.fromstring(data)


def _rels(z, part):
    """{rId: (類型, 目標路徑)}"""
    base, name = posixpath.split(part)
    path = f"{base}/_rels/{name}.rels"
    if path not in z.namelist():
        return {}
    return {r.get("Id"): (r.get("Type", "").rsplit("/", 1)[-1], posixpath.normpath(posixpath.join(base, r.get("Target", ""))).lstrip("/") if not r.get("Target", "").startswith("/") else r.get("Target")[1:])
            for r in _xml(z, path) if r.get("TargetMode") != "External"}


_SKIP = {"Fallback", "del", "moveFrom", "delText", "instrText", "pPr", "rPr", "rPh"}   # rPh 是 Excel 的注音；Fallback 是同一段的另一份；del / moveFrom 是已經刪掉、搬走的


def _inline(el):
    """一段裡的文字。"""
    out = ""
    for c in el:
        t = _tag(c)
        if t in _SKIP or t == "fld" and c.get("type") == "slidenum":
            continue
        if t == "drawing" and any(_tag(x) == "blip" for x in c.iter()):   # 標出圖在哪裡
            alt = next((x.get("descr") or "" for x in c.iter() if _tag(x) == "docPr"), "")
            out += f"〔圖片{'：' + alt[:80] if alt else ''}〕"
        out += (c.text or "") if t == "t" else "\t" if t == "tab" else "\n" if t in ("br", "cr") else "-" if t == "noBreakHyphen" else _inline(c)
    return out


def _top(el, tag):
    """最外層的 tag：中間可能隔著內容控制項；格子裡又有表格時，裡面那些不算。"""
    for c in el:
        if _tag(c) == tag:
            yield c
        elif _tag(c) not in _SKIP:
            yield from _top(c, tag)


def _blocks(el, prefix=lambda p: ""):
    """段落和表格，照原本的順序。"""
    out = []
    for c in el:
        t = _tag(c)
        if t in _SKIP:
            continue
        if t == "p":
            s = _inline(c).strip()
            if s:
                out.append(prefix(c) + s)
        elif t == "tbl":
            out += [" | ".join(" ".join(" / ".join(_blocks(x, prefix)).split()) for x in _top(r, "tc")) for r in _top(c, "tr")]
        else:
            out += _blocks(c, prefix)
    return out


def _docx(z):
    names, level = z.namelist(), {}
    if "word/styles.xml" in names:
        for st in _xml(z, "word/styles.xml"):
            m = next((re.fullmatch(r"heading (\d)", _attr(x, "val"), re.I) for x in st if _tag(x) == "name"), None)
            if m:
                level[_attr(st, "styleId")] = int(m[1])

    def prefix(p):
        ppr = next((x for x in p if _tag(x) == "pPr"), ())
        lv = next((level.get(_attr(x, "val"), 0) for x in ppr if _tag(x) == "pStyle"), 0)
        return "#" * lv + " " if lv else "- " if any(_tag(x) == "numPr" for x in ppr) else ""

    out = _blocks(_xml(z, "word/document.xml"), prefix)
    for part, title in (("footnotes", "註腳"), ("endnotes", "尾註")):
        if f"word/{part}.xml" in names:
            notes = _blocks(_xml(z, f"word/{part}.xml"))
            out += [f"## {title}", *notes] if notes else []
    return "\n".join(out)


def _pptx(z):
    """簡報的排版本身就是內容：每個框都附上位置、大小、字級，不壓成一串文字。"""
    main = "ppt/presentation.xml"
    rels, root, out = _rels(z, main), _xml(z, main), []
    size = next(((int(x.get("cx")), int(x.get("cy"))) for x in root if _tag(x) == "sldSz"), (12192000, 6858000))
    for n, rid in enumerate((_attr2(x) for x in root.iter() if _tag(x) == "sldId" and _attr2(x)), 1):   # 分節清單裡也有 sldId，但沒有指到哪一頁
        part = rels[rid][1]
        slide, links = _xml(z, part), _links(z, part)
        lay = links.get("slideLayout")
        places = [_places(_xml(z, x)) for x in (lay, _links(z, lay).get("slideMaster")) if x] if lay else []
        boxes = []
        _boxes(slide, places, (1, 0, 1, 0), boxes)
        out.append(f"## 第 {n} 頁" + ("（隱藏）" if slide.get("show") == "0" else ""))
        for rect, font, text, at in sorted(boxes, key=lambda b: (round(8 * b[3][1] / size[1]), b[3][0]) if b[3] else (0, 0)):   # 高度差不多的算同一排，由左到右；同一組的放在一起
            pc = "左{} 上{} 寬{} 高{}".format(*(round(100 * v / size[i % 2]) for i, v in enumerate(rect))) if rect else "位置不明"
            out.append(f"[{pc}{f' 字{font}' if font else ''}] {text}")
        if "notesSlide" in links:
            notes = _blocks(_xml(z, links["notesSlide"]))
            out += ["（備忘稿）", *notes] if notes else []
        if sum(map(len, out)) > ENOUGH:
            break
    return "\n".join(out)


def _links(z, part):
    return {k: v for k, v in _rels(z, part).values()}


def _rect(el):
    """圖形自己寫的 (左, 上, 寬, 高)；沒寫（沿用版面配置）就是 None。群組另外要裡面的座標。"""
    x = next((e for c in el if _tag(c) in ("spPr", "grpSpPr") for e in c if _tag(e) == "xfrm"), None)
    x = next((e for e in el if _tag(e) == "xfrm"), None) if x is None else x
    if x is None:
        return None, None
    v = {_tag(e): e for e in x}
    pair = lambda a, b: (*(int(v[a].get(k, 0)) for k in ("x", "y")), *(int(v[b].get(k, 0)) for k in ("cx", "cy"))) if a in v and b in v else None
    return pair("off", "ext"), pair("chOff", "chExt")


def _ph(el):
    return next((x for x in el.iter() if _tag(x) == "ph"), None)


def _places(root):
    """版面配置裡每個預留位置的位置：{idx 或類型: 位置}"""
    got = {}
    for sp in root.iter():
        ph = _ph(sp) if _tag(sp) == "sp" else None
        r = _rect(sp)[0] if ph is not None else None
        if r:
            got.setdefault(ph.get("type", "body"), r)
            if ph.get("idx"):
                got.setdefault("#" + ph.get("idx"), r)
    return got


def _boxes(el, places, move, out, group=None):
    kx, dx, ky, dy = move
    for c in el:
        t = _tag(c)
        if t == "grpSp":
            r, inner = _rect(c)
            m = move
            if r and inner and inner[2] and inner[3]:
                gx, gy = r[2] / inner[2], r[3] / inner[3]
                m = (kx * gx, kx * (r[0] - inner[0] * gx) + dx, ky * gy, ky * (r[1] - inner[1] * gy) + dy)
            _boxes(c, places, m, out, group or r)
        elif t in ("sp", "pic", "graphicFrame", "cxnSp"):
            r, ph = _rect(c)[0], _ph(c)
            if r:
                r = (r[0] * kx + dx, r[1] * ky + dy, r[2] * kx, r[3] * ky)
            elif ph is not None:
                kind = ph.get("type", "body")
                r = next((g[k] for g in places for k in ("#" + ph.get("idx", ""), kind, {"ctrTitle": "title", "subTitle": "body"}.get(kind, "")) if k in g), None)
            kids = {_tag(x) for x in c.iter()}
            text = " / ".join(_blocks(c)).replace("\n", " / ")
            if t == "pic" or t == "graphicFrame" and "tbl" not in kids:
                alt = next((x.get("descr") or "" for x in c.iter() if _tag(x) == "cNvPr"), "")
                text = f"〔{'圖片' if t == 'pic' else '圖表'}{'：' + alt[:80] if alt else ''}〕"
            font = next((int(x.get("sz")) // 100 for x in c.iter() if _tag(x) in ("rPr", "defRPr") and (x.get("sz") or "").isdigit()), 0)
            if text:
                out.append((r, font, text, group or r))
        elif t not in _SKIP:
            _boxes(c, places, move, out, group)


def _attr2(el):
    """r:id（有命名空間的那個 id，不是一般的 id）。"""
    return next((v for k, v in el.attrib.items() if k.endswith("}id")), "")


def _kinds(z):
    """每個樣式的數字要怎麼顯示：date、time（累計時數）、% 或空的。沒有這個，Excel 的日期會變成 45000 這種數字。"""
    if "xl/styles.xml" not in z.namelist():
        return []
    root, code = _xml(z, "xl/styles.xml"), {9: "0%", 10: "0.00%", 46: "[h]:mm:ss"}
    code.update({n: "yyyy" for n in (*range(14, 23), *range(27, 37), 45, 47, *range(50, 59))})
    code.update({int(x.get("numFmtId")): x.get("formatCode", "") for x in root.iter() if _tag(x) == "numFmt"})

    def kind(c):
        if re.search(r"\[(h+|m+|s+)\]", c, re.I):
            return "time"
        c = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.|_.|\*.', "", c)
        return "%" if "%" in c else "date" if re.search(r"[ymdhs]", c, re.I) else ""
    xfs = next((x for x in root if _tag(x) == "cellXfs"), ())
    return [kind(code.get(int(x.get("numFmtId", 0)), "")) for x in xfs]


def _number(v, kind, y1904):
    try:
        x = float(v)
    except ValueError:
        return v
    if kind == "%":
        return f"{x * 100:.12g}%"
    if kind == "time":
        s = round(x * 86400)
        return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}"
    if kind == "date" and 0 <= x < 2958466:
        if x < 1 and not y1904:
            return (datetime(2000, 1, 1) + timedelta(seconds=round(x * 86400))).strftime("%H:%M:%S")
        # 1900 年那套把不存在的 1900-02-29 也算一天，之前的日期要補回來
        t = (datetime(1904, 1, 1) if y1904 else datetime(1899, 12, 30 if x >= 60 else 31)) + timedelta(seconds=round(x * 86400))
        return t.strftime("%Y-%m-%d" if t.time() == datetime.min.time() else "%Y-%m-%d %H:%M:%S")
    return v if re.fullmatch(r"-?\d+", v) else f"{x:.15g}"


def sheet_text(raw, enough=30_000_000):
    """Excel 檔的全部儲存格（to_text 只讀前面 ENOUGH 個字）。"""
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            return _CTRL.sub("", _xlsx(z, enough)) if "xl/workbook.xml" in z.namelist() else ""
    except (zipfile.BadZipFile, KeyError, ET.ParseError, IndexError, TypeError, AttributeError, OverflowError, NotImplementedError, RuntimeError, OSError, EOFError, zipfile.zlib.error) as e:
        raise ValueError(f"讀不出內容：{type(e).__name__}") from None


def _xlsx(z, enough=ENOUGH):
    names, main = z.namelist(), "xl/workbook.xml"
    shared = [_inline(si) for si in _xml(z, "xl/sharedStrings.xml") if _tag(si) == "si"] if "xl/sharedStrings.xml" in names else []
    book, rels, kinds, out, size = _xml(z, main), _rels(z, main), _kinds(z), [], 0
    y1904 = any(_tag(x) == "workbookPr" and x.get("date1904") in ("1", "true") for x in book)
    for sh in (x for x in book.iter() if _tag(x) == "sheet"):
        kind, part = rels[_attr2(sh)]
        if kind != "worksheet":
            continue
        out.append(f"## 工作表：{sh.get('name')}" + ("（隱藏）" if sh.get("state", "visible") != "visible" else ""))
        with _open(z, part) as f:
            for _, row in ET.iterparse(f):
                if _tag(row) != "row":
                    continue
                cells, wide = {}, 0
                for k, c in enumerate(x for x in row if _tag(x) == "c"):
                    if size + wide > enough:   # 很小的檔案也能讓每一格都指到同一段很長的文字，整列讀完會吃光記憶體
                        break
                    letters = re.match(r"[A-Z]*", c.get("r", ""))[0]
                    col = sum((ord(a) - 64) * 26 ** i for i, a in enumerate(reversed(letters))) if letters else k + 1
                    v = next((x.text or "" for x in c if _tag(x) == "v"), None)
                    t = c.get("t", "n")
                    if t == "inlineStr":
                        v = "".join(_inline(x) for x in c if _tag(x) == "is")
                    elif v is None:   # 有公式、沒有算好的結果（多半是程式產生的檔案）
                        v = next(("=" + (x.text or "") for x in c if _tag(x) == "f"), "")
                    elif t == "s":
                        v = shared[int(v)]
                    elif t == "b":
                        v = "TRUE" if v == "1" else "FALSE"
                    elif t == "n":
                        s = int(c.get("s", 0))
                        v = _number(v, kinds[s] if s < len(kinds) else "", y1904)
                    if v.strip() and col <= 16384:
                        cells[col] = " ".join(v.split())
                        wide += len(cells[col])
                if cells:
                    line = f"{row.get('r', '')}\t" + "\t".join(cells.get(i, "") for i in range(1, max(cells) + 1))
                    out.append(line)
                    size += len(line)
                row.clear()
                if size > enough:
                    return "\n".join(out)
    return "\n".join(out)
