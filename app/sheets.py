"""Excel 檔：檢查 AI 給的表格和公式，再組成 .xlsx。內容來自 AI，一律當成不可信。"""
import ast
import re
from datetime import date

import office

KINDS = ("text", "number", "percent", "date")
# 只准用會算數、查表的函數：HYPERLINK、WEBSERVICE、DDE 這類可以連到外面的都不行
FUNCS = set("SUM AVERAGE MIN MAX COUNT COUNTA COUNTIF COUNTIFS SUMIF SUMIFS AVERAGEIF SUMPRODUCT PRODUCT MEDIAN IF IFERROR AND OR NOT "
            "ROUND ROUNDUP ROUNDDOWN INT ABS MOD SQRT RANK LARGE SMALL INDEX MATCH VLOOKUP LEFT RIGHT MID LEN TRIM DATE YEAR MONTH DAY TODAY".split())
_REF = re.compile(r"(?:('(?:[^']|'')+'|[^\W\d]\w*)!)?\$?([A-Z]{1,3})\$?([1-9]\d*)(?::\$?([A-Z]{1,3})\$?([1-9]\d*))?(?![\w(])")
# 至少要幾個參數，沒列的至少 1 個（TODAY 不用）：少了 Excel 會說整份檔案壞了
_ARGS = {"TODAY": 0, **dict.fromkeys("COUNTIF COUNTIFS SUMIF AVERAGEIF IF IFERROR ROUND ROUNDUP ROUNDDOWN MOD RANK LARGE SMALL INDEX MATCH".split(), 2),
         **dict.fromkeys("SUMIFS VLOOKUP MID DATE".split(), 3)}
# 最多幾個參數：多了 Excel 也會說整份檔案壞了。沒列的不限（SUM、AND 這類）
_MOST = {"TODAY": 0, **dict.fromkeys("NOT INT ABS SQRT LEN TRIM YEAR MONTH DAY".split(), 1), **dict.fromkeys("COUNTIF IFERROR ROUND ROUNDUP ROUNDDOWN MOD LARGE SMALL LEFT RIGHT".split(), 2),
         **dict.fromkeys("SUMIF AVERAGEIF IF RANK MATCH MID DATE".split(), 3), "INDEX": 4, "VLOOKUP": 4}
_SUM_ROW = re.compile(r"\s*(合計|總計|小計|總和|平均)")


def _col(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _num(letters):
    return sum((ord(a) - 64) * 26 ** i for i, a in enumerate(reversed(letters)))


def _day(s):
    """YYYY-MM-DD → date；不存在的日期、Excel 放不下的（1901 年以前）回傳 None，當文字處理。"""
    m = re.fullmatch(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
    try:
        return date(*map(int, m.groups())) if m and int(m[1]) >= 1901 else None
    except ValueError:
        return None


def _cut(s, n):
    """最多 n 個字，照 Excel 的算法：表情符號算兩個。"""
    return s.encode("utf-16-le", "ignore")[:2 * n].decode("utf-16-le", "ignore")


def _cell(v, kind):
    """→ 數字、日期或文字。看不懂的照原樣當文字，不亂猜。"""
    if isinstance(v, bool) or v is None:
        return {True: "是", False: "否"}.get(v, "")
    if isinstance(v, (int, float)):
        return v if abs(v) < 1e15 else str(v)   # Excel 只記得住 15 位數
    s = office._str(v, 2000, True)
    if s.startswith("=") or kind == "text":
        return s
    if kind == "date":
        return _day(s).isoformat() if _day(s) else s
    m = re.fullmatch(r"(-?(?:[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d*|0)(?:\.\d+)?)(%?)", s)   # 0050、0912… 是代號、電話：變成數字，前面的 0 就不見了
    x = float(m[1].replace(",", "")) / (100 if m[2] else 1) if m else None
    return s if x is None or abs(x) >= 1e15 else int(x) if x.is_integer() else x


def _reads(f):
    """公式寫得完整嗎（括號、運算符號、參數個數）？換成 Python 的寫法，交給 ast 看。f：格子已經換成 1、文字換成 0 的公式。"""
    if re.search(r"\*\*|//|<<|>>", f):   # Python 有、Excel 沒有的符號
        return False
    f = re.sub(r"[0-9]+(\.[0-9]*)?|\.[0-9]+", " 1 ", f).replace("<>", "<").replace("^", "**").replace("&", "+").replace("%", " *1 ")
    f = re.sub(r"(?<![<>])=", "==", f)
    f = re.sub(r"(?<=[(,])(?=\s*,)|(?<=,)(?=\s*\))", " 1 ", f)   # 參數可以留空：IF(A1,,2)
    try:
        top = ast.parse(" ".join(f.split()), mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    calls = [n for n in ast.walk(top) if isinstance(n, ast.Call)]
    names = {id(c.func) for c in calls}
    return not isinstance(top, ast.Tuple) and all(
        isinstance(c.func, ast.Name) and not c.keywords and _ARGS.get(c.func.id, 1) <= len(c.args) <= _MOST.get(c.func.id, 255) for c in calls) and not any(
        isinstance(n, ast.Starred) or isinstance(n, ast.Tuple) and not n.elts or isinstance(n, ast.Name) and id(n) not in names and n.id not in ("TRUE", "FALSE") for n in ast.walk(top))


def _check(f, at, sheet, sizes):
    """公式只能用認得的函數、只能指到有資料的格子。shortcut: 只抓直接算到自己的，兩格互相引用要 Excel 打開才會提醒。"""
    def bad(why):
        raise ValueError(f"工作表「{sheet}」{_col(at[1])}{at[0]} 的公式 {f[:80]} {why}")
    rest = re.sub(r"""'(?:[^']|'')*'|"[^"]*\"""", lambda m: m[0] if m[0][0] == "'" else "0", f[1:])   # 表名裡的雙引號不是文字的開頭
    for name, c1, r1, c2, r2 in _REF.findall(rest):
        name = name[1:-1].replace("''", "'") if name.startswith("'") else name or sheet
        rows, cols = sizes.get(name.lower()) or bad(f"指到不存在的工作表「{name}」")
        r, c = sorted((int(r1), int(r2 or r1))), sorted((_num(c1), _num(c2 or c1)))
        if r[1] > rows or c[1] > cols:
            bad(f"指到沒有資料的格子（這張表只到 {_col(cols)}{rows}）")
        if name.lower() == sheet.lower() and r[0] <= at[0] <= r[1] and c[0] <= at[1] <= c[1]:
            bad("把自己也算進去了")
    rest = _REF.sub(" 1 ", rest).upper()
    for fn in re.findall(r"([A-Za-z_][\w.]*)\s*\(", rest):
        if fn not in FUNCS:
            bad(f"用了不能用的函數 {fn}")
    if not re.fullmatch(r"[\sA-Z0-9.,()+\-*/^&<>=%]+", rest) or not _reads(rest):
        bad("看不懂，或少了括號、參數。範圍要寫成 B2:B10，不能寫整欄 B:B")


def whole(st, rows):
    """App 收集的一組資料 → 一整張工作表，不用 AI 抄。rows：bulk.table 的結果。"""
    names = {"name": "名稱", **st["fields"]}
    plain = lambda v: re.sub(r"^[=\s]+", "", str(v))   # 網頁來的文字不能變成公式
    nums = {}   # 整欄都是數字的 → {欄位: ([數字], 單位)}。「2,485,387 人」要存成數字才能算，單位放到標題；單位不一樣的照原樣當文字
    for f, t in names.items():
        got = [re.fullmatch(r"([-−]?[\d,]*\d(?:\.\d+)?)\s*([^\d\s,.%~～\-–以約][^\d%~～\-–]{0,9})?", plain(r[f]).strip()) if r[f] else None for r in rows]
        units = {(m[2] or "").strip() for m in got if m}
        if units and all(m and isinstance(_cell(m[1].replace("−", "-"), "number"), (int, float)) for m, r in zip(got, rows) if r[f]) and (len(units) == 1 or len(units - {""}) == 1 and max(units) in t):
            nums[f] = [m[1].replace("−", "-") if m else "" for m in got], max(units)
    title = lambda f: names[f] + (f"（{nums[f][1]}）" if f in nums and nums[f][1] and nums[f][1] not in names[f] else "")
    more = {"怎麼選的": lambda r: "\n".join(r["_why"].values()), "別的選擇": lambda r: "\n".join("；".join(v) for v in r["_other"].values() if v),
            "待確認的欄位": lambda r: "、".join(names[f] for f in r["_maybe"]), "沒有查到的欄位": lambda r: "、".join(names[f] for f in r["_unsure"]), "來源": lambda r: r["_source"]}
    return {"columns": [*({"name": title(f), "kind": "number" if f in nums else "text"} for f in names), *({"name": t, "kind": "text"} for t in more)],
            "rows": [[*(nums[f][0][i] if f in nums else plain(r[f]) for f in names), *(plain(get(r)) for get in more.values())] for i, r in enumerate(rows)]}


def clean(j, ready=()):
    """ready：{代號: whole() 的結果}，工作表寫 data 的由 App 整份放進去。"""
    if not isinstance(j, dict) or not isinstance(j.get("sheets"), list):
        raise ValueError("最後沒有附上格式正確的 JSON")
    out, used = [], set()
    for s in j["sheets"][:10]:
        code = str(s.get("data") or "") if isinstance(s, dict) else ""
        if code in ready:
            s = {**s, **ready[code]}
        if not isinstance(s, dict) or not isinstance(s.get("rows"), list) or not isinstance(s.get("columns"), list):
            continue
        cols = [{"name": office._str(c.get("name"), 80), "kind": c.get("kind") if c.get("kind") in KINDS else "text"}
                for c in s["columns"][:40] if isinstance(c, dict)]
        base = re.sub(r"[\[\]:*?/\\\"]", " ", office._str(s.get("name"), 31)).strip("' ")
        base = _cut(base, 31)
        base = "歷史" if base.lower() == "history" else base or f"工作表{len(out) + 1}"   # History 是 Excel 保留的名稱
        name, n = base, 1
        while name.lower() in used:
            n += 1
            name = f"{_cut(base, 27)} {n}"
        rows = [[_cell(r[i] if i < len(r) else None, c["kind"]) for i, c in enumerate(cols)] for r in (x if isinstance(x, list) else [] for x in s["rows"][:2000])]
        while rows and not any(v != "" for v in rows[-1]):   # 只去掉最後面的空白列：中間的拿掉，公式就會指到別列
            rows.pop()
        if cols and rows:
            used.add(name.lower())
            out.append({"name": name, "columns": cols, "rows": rows, **({"data": code} if code in ready else {})})
    if not out:
        raise ValueError("沒有任何有資料的工作表")
    sizes = {s["name"].lower(): (len(s["rows"]) + 1, len(s["columns"])) for s in out}
    for s in out:
        for r, row in enumerate(s["rows"], 2):
            for c, v in enumerate(row, 1):
                if isinstance(v, str) and v.startswith("="):
                    _check(v, (r, c), s["name"], sizes)
    return {"title": office._str(j.get("title"), 120) or out[0]["name"], "sheets": out}


def xlsx(path, book):
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    font = lambda more: f'<font>{more}<name val="{office.FONTS["正黑體"]}"/></font>'
    fill = lambda c: f'<fill><patternFill patternType="solid"><fgColor rgb="FF{c}"/></patternFill></fill>'
    side = "".join(f'<{s} style="thin"><color rgb="FFD5CFE6"/></{s}>' for s in ("left", "right", "top", "bottom"))
    fmts = (0, 3, 4, 164, 165)   # 文字、整數、小數、百分比、日期
    xf = lambda fmt, bold, wrap: (f'<xf numFmtId="{fmt}" fontId="{bold * 2}" fillId="{bold * 3}" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" '
                                  f'applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"{wrap}/></xf>')
    styles = (f'<styleSheet {ns}><numFmts count="2"><numFmt numFmtId="164" formatCode="0.0%"/><numFmt numFmtId="165" formatCode="yyyy\\-mm\\-dd"/></numFmts>'
              f'<fonts count="3">{font("<sz val=\"11\"/>")}{font(f"<b/><sz val=\"11\"/><color rgb=\"FF{office._TEXT}\"/>")}{font("<b/><sz val=\"11\"/>")}</fonts>'
              f'<fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>{fill(office._BG)}{fill("FFF0C2")}</fills>'
              f'<borders count="2"><border><left/><right/><top/><bottom/></border><border>{side}</border></borders>'
              '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="12"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
              '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>'
              + "".join(xf(f, b, "" if f else ' wrapText="1"') for b in (0, 1) for f in fmts)
              + '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles><dxfs count="1"><dxf><numFmt numFmtId="166" formatCode="#,##0.00"/></dxf></dxfs></styleSheet>')
    width = lambda v: max((sum(2 if ord(a) > 0x2e7f else 1 for a in line) for line in str(v).split("\n")), default=0)
    text = lambda at, st, v: f'<c r="{at}" s="{st}" t="inlineStr"><is><t xml:space="preserve">{office._q(v)}</t></is></c>'
    parts, types = {"xl/styles.xml": styles}, {"xl/styles.xml": "application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"}
    for n, s in enumerate(book["sheets"], 1):
        cols, rows, body = s["columns"], s["rows"], ""
        last = _col(len(cols))
        whole = [all(isinstance(r[i], int) or isinstance(r[i], str) for r in rows) for i in range(len(cols))]
        sums = [bool(_SUM_ROW.match(str(r[0]))) for r in rows]
        for r, row in enumerate(rows, 2):
            body += f'<row r="{r}">'
            for i, v in enumerate(row):
                kind, at = cols[i]["kind"], f"{_col(i + 1)}{r}"
                st = 2 + 5 * sums[r - 2] + {"text": 0, "number": 1 if whole[i] else 2, "percent": 3, "date": 4}[kind]
                if isinstance(v, str) and v.startswith("="):
                    body += f'<c r="{at}" s="{st}"><f>{office._q(v[1:])}</f></c>'
                elif isinstance(v, str) and kind == "date" and _day(v):
                    body += f'<c r="{at}" s="{st}"><v>{(_day(v) - date(1899, 12, 30)).days}</v></c>'
                else:
                    body += text(at, st, v) if isinstance(v, str) else f'<c r="{at}" s="{st}"><v>{v!r}</v></c>'
            body += "</row>"
        data = len(rows) + 1
        while data > 2 and sums[data - 2]:   # 合計不跟著篩選、排序
            data -= 1
        size = "".join(f'<col min="{i}" max="{i}" customWidth="1" width="{min(50, max(10, 4 + max(width(c["name"]), *(width(r[i - 1]) for r in rows if not str(r[i - 1]).startswith("=")), 0)))}"/>'
                       for i, c in enumerate(cols, 1))
        # 公式算出來有小數時才顯示小數，不然 1000.5 會被看成 1,001
        auto = "".join(f'<conditionalFormatting sqref="{_col(i)}2:{_col(i)}{len(rows) + 1}"><cfRule type="expression" dxfId="0" priority="{i}"><formula>MOD({_col(i)}2,1)&lt;&gt;0</formula></cfRule></conditionalFormatting>'
                       for i, c in enumerate(cols, 1) if c["kind"] == "number" and whole[i - 1])
        parts[f"xl/worksheets/sheet{n}.xml"] = (
            f'<worksheet {ns}><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr><sheetViews><sheetView workbookViewId="0"{" tabSelected=\"1\"" if n == 1 else ""}>'
            '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="18" customHeight="0"/>'
            f'<cols>{size}</cols><sheetData><row r="1" ht="26" customHeight="1">{"".join(text(f"{_col(i)}1", 1, c["name"]) for i, c in enumerate(cols, 1))}</row>{body}</sheetData>'
            f'<autoFilter ref="A1:{last}{data}"/>{auto}<pageSetup paperSize="9" orientation="landscape" fitToHeight="0"/></worksheet>')
        types[f"xl/worksheets/sheet{n}.xml"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"
    names = "".join(f'<sheet name="{office._q(s["name"])}" sheetId="{n}" r:id="rId{n}"/>' for n, s in enumerate(book["sheets"], 1))
    parts["xl/workbook.xml"] = f'<workbook {ns} xmlns:r="{office._NS_R}"><sheets>{names}</sheets><calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>'
    parts["xl/_rels/workbook.xml.rels"] = office._rels([("worksheet", f"worksheets/sheet{n}.xml") for n in range(1, len(book["sheets"]) + 1)] + [("styles", "styles.xml")])
    types["xl/workbook.xml"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"
    office._package(path, "xl/workbook.xml", parts, types, book["title"])
