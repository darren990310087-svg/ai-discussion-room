"""資料閘道：AI 說的重要事實要附來源和原文摘錄，由 App 用程式比對，不是請 AI 自己保證。
對不上的退回重查一次；還是對不上就標成「沒有依據」，不能當成共識，也不能寫成結論。"""
import re
import unicodedata
from urllib.parse import unquote

NONE = "沒有查到資料"   # AI 自己承認沒有依據：不算作假，但一樣不能寫成事實
SOFT = ("這是推論，不是查到的資料", "AI 自己搜尋的網頁，App 沒辦法核對原文", "這是常識，沒有查來源", "App 打開了網頁，但沒有自動找到對應的句子", "這是以前討論的結論，這次沒有重新找依據",
        "這是討論中問使用者的題目，不是使用者的回答", "原文是真的，但抄的這段沒有寫到這個數字")   # 不退回，但也不能說「已核對」
MIN_QUOTE = 6
MAX_CLAIMS = 8
ASK = """
【資料閘道】App 會用程式核對你的依據，對不上就退回重寫。最後的 JSON 要在最後面多加一個欄位 claims，列出你的答案靠的每個重要事實（最多 %d 項；同意別人時，也要列出你採用的事實）：
"claims": [{"text": "說法（40 字內）", "source": "來源", "quote": "從來源照抄的一小段原文，至少 %d 個字"}]
- source 只能寫這幾種：網址、附加檔案的檔名、專案的「檔名:行號」、「使用者」（題目、回答或途中補充裡寫的）、「推理」（只能是由其他有依據的項目算出來或推出來的）、「常識」（課本程度、不會變的知識；會變的數字、日期、價格、人物、論文、產品規格都不算）、「無」（憑記憶，或查不到）。
- text 裡的金額、數量、規格數字，quote 要抄到同一個數字，不然不算有依據。
- quote 逐字照抄，不要改寫、翻譯或自己拼；原文有雙引號時寫成 \\"。「推理」「常識」「無」不用 quote。
- 寫「無」沒關係，編造來源才會被退回。寫「無」的說法，內文和 proposal 裡都要註明「沒有查到來源」。
- 「沒有來源」和「答案無法確認」是兩回事：判斷得出對錯的就照樣判斷，再說明有沒有來源。本來就無法確認的事不是事實，寫在內文就好，不要列進 claims。
- 「無法確認」只用在盡力之後還是缺資料的時候，而且要寫出缺什麼。能查的先查，看得到的檔案先看，資料夠了就下判斷；推理和計算要做到底，再把答案代回每個條件，寫「無解」得先把每種情況都排除。不可以因為麻煩、步驟多就寫無法確認、留給別人，或填估計值。
- 沒列進 claims 的事實，一律當成沒有證實。答案裡沒有事實（例如只是選喜好）就給空陣列。""" % (MAX_CLAIMS, MIN_QUOTE)

ASK_URL = """
- 用你內建的搜尋查到、但看不到網頁原文時：source 照樣寫那個網頁的網址，quote 留空字串，App 會自己打開網頁找。這時 text 要寫出具體的數字或日期。不要因為看不到原文就寫「無」，也不要自己編一段原文。"""

_CITE = re.compile(r"([\w./\\-]*\w\.[A-Za-z]{1,6}):(\d+)(?:\s*[-~–]\s*(\d+))?")


def _norm(s):
    """比對用：不管空白、全形半形、大小寫、引號，也去掉 App 加上的行號。"""
    s = re.sub(r"(?m)^\s*\d+\|", "", unicodedata.normalize("NFKC", str(s or "")))
    return re.sub(r"[\s\"'“”‘’「」『』`\\]+", "", s).lower()


def _apart(s):
    """相鄰的兩個數字（表格的兩格、「12, 100」）去掉空白後會黏成一個：先隔開。"""
    return re.sub(r"(?<=[\d.,])\s+(?=\d)", "\0", str(s or ""))


def _parts(quote):
    """摘錄的每一段（中間可以用 … 省略）。句尾多寫的句號、逗號不算；數字後面的留著，不然 10. 會對到 100。"""
    return [p for p in (re.sub(r"(?<=\D)[.。,;]$", "", _norm(x)) for x in re.split(r"…+|\.{3,}", str(quote or ""))) if p]


def _has(hay, quote):
    """摘錄的每一段都真的出現在來源裡。"""
    hay, at, parts = _norm(_apart(hay)), 0, _parts(quote)
    for p in parts:   # 照順序、數字要完整：不然「100萬」對得上「2100萬」，前後兩句倒過來拼也看不出來
        m = re.compile((r"(?<!\d)(?<!\d[.,])" if p[0].isdigit() else "") + re.sub(r"(?<=[\d.,])(?=\d)", "\0?", re.escape(p)) + (r"(?![.,]?\d)" if p[-1].isdigit() else "")).search(hay, at)
        if not m:
            return False
        at = m.end()
    return bool(parts)


def _user(quote, user, asked):
    """來源寫「使用者」的。AI 看到的是「題目＋回答」，常連題目一起抄：有抄到回答就算數；只抄題目的不是編造，但也不是使用者說的。"""
    if _has(user, quote):
        return ""
    said, asked = False, [(_norm(q), _norm(a)) for q, a in asked]
    for p in _parts(quote):
        over = [t.find(p) + len(p) - len(head) for q, a in asked for head, t in ((q, q + a), (f"q:{q}a:", f"q:{q}a:{a}")) if p in t]   # 超過題目幾個字
        if not over and p not in _norm(user):
            return "使用者的題目、回答和檔案裡都沒有這段話"
        said = said or not over or max(over) > 0
    return "" if said else SOFT[5]


def cites(text):
    """文字裡提到的程式位置 [(檔名, 起, 訖)]。"""
    return list(dict.fromkeys((m[1], int(m[2]), int(m[3] or m[2])) for m in _CITE.finditer(text or "")))


def url_of(src):
    """來源開頭的網址；後面多寫的說明（例如「（官方網站）」）不算。不是網址就回傳空字串。"""
    m = re.match(r"https?://[^\s（）「」『』【】<>，。、；]+", src, re.I)
    u = m[0].rstrip(".,;'\"") if m else ""
    return u[:-1] if u.endswith(")") and u.count(")") > u.count("(") else u


_MON = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_NUM = r"\d{4}-\d{1,2}-\d{1,2}|\d+(?:\.\d+)*"


def _flat(s):
    """比對數字用：去掉千分位；日期統一成 1995-3-1（中文、斜線、民國年、英文都認得），整個日期要一起對，不能只對到其中幾個數字。"""
    s = re.sub(r"(?<=\d),(?=\d{3})", "", unicodedata.normalize("NFKC", s)).lower()
    ymd = lambda y, m, d: f"{int(y)}-{int(m)}-{int(d)}"
    s = re.sub(r"(?<!\d)(\d{4}) ?[年/.-] ?(\d{1,2}) ?[月/.-] ?(\d{1,2})(?!\d)", lambda m: ymd(m[1], m[2], m[3]), s)
    s = re.sub(r"(?<!\d)(\d{2,3}) ?年 ?(\d{1,2}) ?月 ?(\d{1,2})(?!\d)", lambda m: ymd(int(m[1]) + 1911, m[2], m[3]), s)
    mon = "(" + "|".join(_MON) + r")[a-z]*\.?"
    s = re.sub(mon + r" (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})(?!\d)", lambda m: ymd(m[3], _MON.index(m[1]) + 1, m[2]), s)
    return re.sub(r"(?<!\d)(\d{1,2}) " + mon + r",? (\d{4})(?!\d)", lambda m: ymd(m[3], _MON.index(m[2]) + 1, m[1]), s)


_AMOUNT = re.compile(r"(?:[$€£¥]\s*)(\d+(?:\.\d+)?)|(?<![a-z0-9.,-])(\d+(?:\.\d+)?)\s*(?:[元塊%吋]|公[斤克里尺分]|(?:kg|whr?|mah|[gtm]b?|[mg]?hz|nits|[ck]?m|w)(?![a-z]))")


def _full(s):
    """千分位和萬、億換成完整的數字（4萬6,767 → 46767），後面補「元」表示這是數量，不是型號或年份。"""
    def whole(m):
        if not (m[1] or m[2] or "," in (m[3] or "")):
            return m[0]
        n = sum(float((x or "0").replace(",", "")) * k for x, k in zip(m.groups(), (10 ** 8, 10 ** 4, 1)))
        return f"{n:.6f}".rstrip("0").rstrip(".") + "元"
    num = r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    return re.sub(rf"(?=\d)(?:{num}\s*億)?(?:{num}\s*萬)?{num}?", whole, unicodedata.normalize("NFKC", s).lower())


def lacks(text, quote):
    """說法裡的金額、數量，摘錄裡沒有。型號、年份、日期不管：「RTX 5060」「2026 年」不是要核對的數字。"""
    want = {float(a or b) for a, b in _AMOUNT.findall(_full(text))}
    return not want <= {float(n) for n in re.findall(r"\d+(?:\.\d+)?", _full(quote))}


def _words(t):
    """比對主題用：中文兩個字一組，英文一個字一組。"""
    return {w[i:i + 2] for w in re.findall(r"[\u4e00-\u9fff]+", t) for i in range(len(w) - 1)} | set(re.findall(r"[a-z]{3,}", t))


def find(page, text):
    """AI 只給網址、沒有原文：在網頁裡找說的是同一件事的那句話。數字要全部出現，主題的字也要有四成一樣；找不到就回傳空字串。"""
    page, text = _flat(page), _flat(text)
    nums, words = set(re.findall(_NUM, text)), _words(text)
    key = max(nums, key=len, default="")
    if len(key) < 2 or not words:   # 沒有像樣的數字：太容易剛好碰到，不算
        return ""
    has = lambda n, s: re.search(rf"(?<![\d.-]){re.escape(n)}(?!\.?\d)", s)
    for k, m in enumerate(re.finditer(rf"(?<![\d.-]){re.escape(key)}(?!\.?\d)", page)):
        if k >= 300:
            break
        near = page[max(0, m.start() - 80):m.end() + 80]
        if all(has(n, near) for n in nums) and len(words & _words(near)) >= .4 * len(words):
            return near.strip()
    return ""


THIN = 500   # 網頁看得到的字比這還少：內容多半是另外載入的，找不到原文也不能說 AI 造假


def _why(src, quote, user, pages, lines_of, opened=None, asked=()):
    """這個說法有什麼問題；核對通過就回傳空字串。"""
    src = " ".join(src.split())   # 中間有換行時，下面會認不出檔名
    if src.startswith("推理"):
        return SOFT[0]
    if src.startswith("常識"):
        return SOFT[2]
    if not src or re.fullmatch(r"(無|沒有|(憑)?記憶|不確定|未查證|無法確認)([（(，,、：:\s].*)?", src):
        return NONE
    url = url_of(src)
    if len(_norm(quote)) < MIN_QUOTE:
        return f"沒有附原文摘錄（至少 {MIN_QUOTE} 個字）"
    if src.startswith("使用者"):
        return _user(quote, user, asked)
    if url:
        if pages is None:   # AI 內建的搜尋：App 看不到它查了什麼，只能自己打開它引用的網址
            got = (opened or {}).get(url)
            if got and any(_has(t, quote) for t in got):
                return ""
            return "App 打開這個網頁，找不到這段原文" if got and len(_norm(got[0])) >= THIN else SOFT[1]
        at = unquote(url.split("#")[0].rstrip("/"))   # 中文網址有兩種寫法
        page = next((t for u, t in pages.items() if unquote(u) == at), None)
        return "這個網址不在查到的資料裡" if page is None else "" if _has(page, quote) else "網頁裡找不到這段原文"
    m = re.fullmatch(r"(.+?)(?::(\d+(?:\s*[-~–,、/]\s*\d+)*))?", src)   # 行號可以寫好幾段：6,22
    lines = lines_of(m[1])
    if not lines:
        return "找不到這個來源"
    if m[1].startswith("以前的討論"):   # AI 自己以前說的話，不能拿來證明自己是對的
        return SOFT[4] if _has("\n".join(lines), quote) else "檔案裡找不到這段原文"
    if not _has("\n".join(lines), quote):
        return "檔案裡找不到這段原文"
    at = [int(x) for x in re.findall(r"\d+", m[2] or "")]
    if at and not _has("\n".join(lines[max(0, min(at) - 6):max(at) + 5]), quote):
        return "原文是真的，但不在這幾行"
    return ""


def urls(claims):
    """依據裡附的網址。"""
    return [u for c in (claims if isinstance(claims, list) else [])[:MAX_CLAIMS] if isinstance(c, dict) and (u := url_of(str(c.get("source") or "").strip()[:300]))]


def check(claims, user, pages, lines_of, opened=None, asked=()):
    """逐項核對 → [{"text","source","quote","ok","why"}]（ok 但有 why = 沒辦法核對）；AI 沒有附 claims 就回傳 None。
    pages：App 查到的 {網址: 內容}，None = App 看不到內容，改看 opened：App 自己打開的 {網址: (文字, 原始碼) 或 None}。lines_of(檔名)：那個檔案的每一行，沒有就是空的。asked：[(問使用者的題目, 回答)]。"""
    if not isinstance(claims, list):
        return None
    out = []
    for c in claims[:MAX_CLAIMS]:
        if not isinstance(c, dict) or not str(c.get("text") or "").strip():
            continue
        if "無法確認" in str(c["text"]) and not str(c.get("quote") or "").strip():   # 說的是「不知道」，不是在主張事實
            continue
        c = {k: str(c.get(k) or "").strip()[:n] for k, n in (("text", 200), ("source", 300), ("quote", 400))}
        if len(c["quote"]) == 400:
            c["quote"] = re.sub(r"\d[\d.,]*$", "", c["quote"])   # App 自己切斷的：剛好切在數字中間，會對不上原文
        if pages is None and url_of(c["source"]) and len(_norm(c["quote"])) < MIN_QUOTE:   # 只看到搜尋摘要、沒有原文：App 自己找
            got = (opened or {}).get(url_of(c["source"]))
            c["quote"] = find(got[0], c["text"]) if got else ""
            out.append({**c, "ok": True, "why": "" if c["quote"] else SOFT[3] if got else SOFT[1], "found": bool(c["quote"])})
            continue
        why = _why(c["source"], c["quote"], user, pages, lines_of, opened, asked)
        if not why and not c["source"].startswith("使用者") and lacks(c["text"], c["quote"]):   # 抄了真的句子，卻拿來撐沒寫在裡面的數字
            why = SOFT[6]
        out.append({**c, "ok": not why or why in SOFT, "why": why})
    return out


def backs(claim, now):
    """這個依據講的是不是同一個答案：編號是 AI 對的，對不上就不能拿來撐可信度。
    數字要全部出現在原文裡（只有年份可以寫在說法裡）；沒有數字的，用詞要有四成一樣。寧可少算，不可以多算。"""
    said, quote = (_flat(t) for t in (f"{claim['text']} {claim['quote']}", claim["quote"]))
    want, words = set(re.findall(_NUM, _flat(now))), _words(_flat(now))
    if want:
        main = {n for n in want if not re.fullmatch(r"(19|20)\d\d", n)} or want
        return main <= set(re.findall(_NUM, quote)) and want <= set(re.findall(_NUM, said))
    return bool(words) and len(words & _words(said)) >= .4 * len(words)


def origins(claims):
    """這幾個核對過的依據算幾個來源 → 名稱。同一個網站只算一個；原文一字不差的多半是轉載，也只算一個。
    shortcut: 換句話說的轉載、同一個單位的不同網站看不出來，要更準得另外比對內容。"""
    out, seen = [], set()
    for c in claims:
        src, quote = c["source"], _norm(c["quote"])
        name = re.sub(r"^https?://(www\.)?|[/:?#].*$", "", url_of(src).lower()) or ("你提供的內容" if src.startswith("使用者") else re.sub(r":\d.*$", "", src))
        if name not in out and quote not in seen:
            out.append(name)
        seen.add(quote)
    return out


def faked(claims):
    """附了來源卻對不上的說法。"""
    return [c for c in claims or [] if not c["ok"] and c["why"] != NONE]


def note(m):
    """給其他 AI 看的查核結果，接在發言後面。舊紀錄沒有查核過就不說。"""
    if "claims" not in m:
        return ""
    if m["claims"] is None:
        return "\n【App 查核】這次沒有附依據，裡面的事實都還沒有證實。"
    bad = [f"「{c['text']}」（{c['why']}）" for c in m["claims"] if not c["ok"]]
    return f"\n【App 查核】這些說法沒有依據，不能當成事實，也不能當成同意的理由：{'；'.join(bad)}" if bad else ""


def unread(text):
    """沒去看就說無法確認。"""
    return bool(re.search(r"(尚未|還沒|沒有?|未)(有|再|能|直接|逐項|完整|經雙方)*(讀取|讀過|讀完|看過|看完|審查|看到(完整)?(的)?(對應|相關)?(的)?程式)", text))


SHRINK = 1000   # 上一份提案超過這麼多字，才檢查有沒有愈改愈短


def shrunk(j, base):
    """反駁時交出來的提案不到上一份的一半：多半是把對的細節也刪了，下一位又得補回來，愈討論愈散。"""
    mine = str(j.get("proposal") or "").strip()
    return len(base) >= SHRINK and 0 < len(mine) < len(base) / 2 and not str(j.get("stance", "")).lower().startswith("agree") and not same(mine)


def same(mine):
    return bool(re.match(r"[「（(]?同上", mine)) and len(mine) < 20


def longer(answer, base):
    """不到一半：請它選一種。answer：這次沒有因為別的原因退回時，要附上原本的回答。"""
    return (answer and "\n\n# App 檢查：提案變短太多\n你剛才的回答：\n" + answer) + (
        f"\n\n你寫 disagree，但 proposal 不到上一份的一半（上一份 {len(base):,} 字），對的細節也不見了。請重新給出完整的回答，選一種做法：\n"
        "- 只是補正來源、行號、用詞或小細節：改成 stance=agree，proposal 只寫「同上」，要補充的寫在發言裡。\n"
        "- 上一份真的有錯：從它改起，只改錯的地方，其他內容和細節都留著。\n"
        "- 使用者要的就是精簡：照原樣再交一次。")


def send_back(answer, bad, lazy=False):
    if lazy and not bad:
        return ("\n\n# App 查核沒有通過\n你剛才的回答：\n" + answer + "\n\n你這次沒有看任何程式，卻說有些地方沒看過或無法確認。"
                "你現在就可以看：先只輸出 {\"read\": [...]} 指定要看的檔案和行號，看完再判斷對不對，不要留給別人。")
    if not bad:
        return ("\n\n# App 查核沒有通過\n你剛才的回答：\n" + answer +
                "\n\n最後沒有附上規定的 JSON（要有 proposal 和 claims）。請重新給出完整的回答，最後附上 JSON。")
    return ("\n\n# App 查核沒有通過（程式比對的結果，不是其他 AI 的意見）\n你剛才的回答：\n" + answer + "\n\n這些說法對不上來源：\n"
            + "\n".join(f"- 「{c['text']}」（來源：{c['source'] or '無'}）：{c['why']}" for c in bad)
            + "\n\n請重新給出完整的回答。每一項選一種做法：找到真的來源並逐字附上原文；改成 source「無」並註明無法確認；或刪掉這個說法。不可以編造來源。")
