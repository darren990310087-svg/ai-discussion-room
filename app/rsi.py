"""RSI（反覆自我改進）：開發者模式才能用。App 的 AI 們一輪一輪改進 App 自己的程式碼。

可以指定一場自己的討論：先對照現在的程式逐項清點（修好了、還沒修、不成立），再一輪處理一項還沒修的；輪數 0 = 只清點。
沒有指定就由 AI 自己找。每一輪：找一個最值得改的問題 → 寫程式、互相審查 → 跑全部自動測試。沒通過就整輪作廢；通過才留下，下一輪從改好的版本接著做。
安全設計：
- 只改副本（work）。通過測試的版本放在 good，使用者按「套用」才會寫進真正的程式碼，套用前先備份。
- 測試檔不在 AI 看得到、寫得到的資料夾裡；PROTECTED 的檔案（密碼、這個關卡本身）改了就作廢。
- 每個 AI 有每輪的上限，也有整次的上限（totals）：整次用完的 AI 不再參加，剩不到 2 個就停下來。
通過但還沒套用的改進會一直留著：再按開始或只清點，都從那個版本接著做；要丟掉得按「捨棄」。
"""
import ast
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time

import devmode
import engine
import providers
import storage

DIR = os.path.join(storage.APP_DIR, "rsi")
WORK, GOOD, STATE_PATH = os.path.join(DIR, "work"), os.path.join(DIR, "good"), os.path.join(DIR, "state.json")
APP = os.path.join(WORK, "app")
STEPS = os.path.join(DIR, "steps")   # 每一項通過的改進：a = 改之前、b = 改之後（只存有改到的檔案）
MAX_ROUNDS = 10
PROTECTED = {"devmode.py", "rsi.py", "agents.md"}   # agents.md：給 AI 看的說明，只有使用者能改
MAX_ITEMS = 15
STATES = {"已修好": "fixed", "還沒修": "open", "不成立": "invalid", "無法確認": "unsure"}   # 處理過還是沒修好 = failed
PAST_CHARS = 4000
PAST = 20   # 記住最近幾次改過什麼（跨版本），下次才不會重複提一樣的

DULL_STOP = 2   # 連續幾輪都沒有意義就提早停
RISK = "危險度（1 最高）：1 安全漏洞、資料外洩；2 遺失或弄壞使用者的資料、檔案；3 白花額度；4 當掉、卡住、結果錯誤；5 其他精修"
WORTH = """有意義的（二選一）：
- 修正：真的會發生的錯誤、遺失資料、白花額度或安全問題。說得出使用者做了什麼會碰到。會遺失資料的，很少發生也算。
- 精修：使用者看得到或量得到的改善，例如更快、更省額度、少一個步驟、訊息更看得懂。說得出改之前和改之後的差別。
沒有意義的：說不出使用者什麼時候會碰到；只改寫法、命名、註解、排版或搬移程式；已經有保護了又多加一層；很少發生而且沒有後果；跟之前做過的是同一件事；好處說不清楚，卻讓程式更複雜。"""

_stop, _lock, _write = threading.Event(), threading.Lock(), threading.Lock()
S = {}   # on, round, rounds, phase, sid, focus, log, past, source（{id, topic}）, items（[{text, state, note, n}]）, files（通過測試、等著套用的檔案）, base（開始時每個檔案的指紋）, end


def _save():
    os.makedirs(DIR, exist_ok=True)
    with _write:   # 上一次剛結束、下一次就開始時，兩邊會同時存
        text = json.dumps(S, ensure_ascii=False)
        storage._retry(lambda: _put(STATE_PATH + ".tmp", text))
        storage._retry(lambda: os.replace(STATE_PATH + ".tmp", STATE_PATH))


def _put(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def _load():
    if S:
        return
    try:
        S.update(storage._retry(lambda: storage._load_json(STATE_PATH)))
    except FileNotFoundError:
        pass
    except ValueError:
        S["end"] = "RSI 的進度檔壞了，之前通過、還沒安裝的改進已經不能用"
    except OSError as e:   # 檔案在、只是暫時讀不到：不能當成全新的，不然還沒安裝的改進會被蓋掉
        raise ValueError("RSI 的進度檔暫時讀不到（可能被別的程式鎖住），請稍後再試") from e
    if S.get("on"):   # 上次跑到一半 App 就關了：真正的程式碼沒動過，已經通過的還留著
        S.update(on=False, paused=False, phase="", end="App 在途中關掉了")
    for k, v in (("on", False), ("paused", False), ("talk", False), ("round", 0), ("rounds", 0), ("phase", ""), ("sid", ""), ("log", []), ("past", []), ("files", []), ("base", {}), ("end", ""), ("source", None), ("items", []), ("used", {}), ("totals", {}), ("seen", []), ("steps", [])):
        S.setdefault(k, v)
    src = devmode.source_dir() if S["files"] else ""
    if src and _hashes(src) != S["base"]:   # 例如已經用別的方式裝進新版：不要留著一個按了一定失敗的按鈕
        S.update(files=[], steps=[], end="App 的程式碼後來又改過，之前通過的改進已經過期，不能再安裝")
    _half()


def _half():
    if S.get("undo"):   # 安裝到一半就中斷，也沒能換回去
        S.update(files=[], steps=[], end=f"安裝到一半就中斷了，App 的程式碼可能新舊混在一起。完整的原版在 {S['undo']}，把裡面的檔案全部複製回 App 的 app 資料夾就能復原")


def status():
    with _lock:
        _load()
        return {k: v for k, v in S.items() if k not in ("base", "past", "seen")}


def _phase(text):
    S["phase"] = text
    _save()
    while S["paused"] and not _stop.wait(.3):   # 使用者按了暫停：下一步先不要開始
        pass


def _hashes(folder):
    out = {}
    for base, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for n in files:
            p = os.path.join(base, n)
            with open(p, "rb") as f:
                out[os.path.relpath(p, folder)] = hashlib.sha1(f.read()).hexdigest()
    return out


def _copy(src, dst):
    if os.path.isdir(dst):
        storage._retry(lambda: shutil.rmtree(dst))
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))


def _prepare(root, keep):
    """把 App 的程式碼和測試複製一份。測試裡寫死的程式碼位置改指到副本，不然測到的會是沒改過的那一份。
    keep：從上次通過、還沒套用的版本接著做。"""
    if keep:
        _copy(GOOD, APP)
    else:
        _copy(os.path.join(root, "app"), APP)
        _copy(APP, GOOD)
    for n in ("tests", "phone"):   # phone：手機版的測試要對照裡面的檔案
        if os.path.isdir(os.path.join(root, n)):
            _copy(os.path.join(root, n), os.path.join(WORK, n))
    shutil.copy2(os.path.join(root, "build.ps1"), WORK)
    here = b'r"' + APP.encode("utf-8")
    for n in os.listdir(os.path.join(WORK, "tests")):
        if n.endswith(".py"):
            p = os.path.join(WORK, "tests", n)
            with open(p, "rb") as f:
                raw = f.read()
            new = re.sub(rb'r"[A-Za-z]:\\[^"\r\n]*?\\app(?=[\\"])', lambda m: here, raw)
            if new != raw:
                with open(p, "wb") as f:
                    f.write(new)


def _test():
    """在副本上跑全部自動測試 → (有沒有通過, 輸出的最後一段)。"""
    probs = devmode.self_test(APP)   # 語法、未定義的名稱：幾秒就知道，不用等整套測試
    if probs:
        return False, "\n".join(probs)
    run = os.path.join(WORK, "tests", "run.ps1").replace("'", "''")
    try:
        r = providers._exec(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                             f"[Console]::OutputEncoding=[Text.Encoding]::UTF8; & '{run}'; exit $LASTEXITCODE"],
                            _stop, 1800, cwd=WORK, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return False, "測試超過 30 分鐘沒有跑完"
    except providers.Cancelled:
        return False, "已停止"
    return r.returncode == 0, ((r.stdout or "") + (r.stderr or "")).strip()[-2500:]


def _wait(user, sid):
    """等這一場的討論或寫程式結束，回傳最後的紀錄。"""
    while sid in engine._running or sid in engine._settling:
        if _stop.is_set():
            engine.stop(sid)
        else:
            try:
                engine.pause(sid, S["paused"])
            except ValueError:   # 剛好結束
                pass
        time.sleep(0.3)
    d = storage.load_debate(user["sub"], sid)
    if not d:
        raise RuntimeError("RSI 正在用的討論被刪掉了")
    return d


def _check_topic(text):
    return f"""下面是使用者之前一場討論的結論，列了「AI協作討論室」這個 App（就是現在讓你們討論的這個程式）要改的地方。這次只清點，不要改程式，並判斷為不需要寫程式：逐項對照目前的程式碼，看修好了沒有。
- 每一項都要看過對應的程式才能判斷。行號可能已經變了，用「?文字」去找。
- 每一項都要寫：問題是什麼、判斷（只能是「已修好」「還沒修」「不成立」「無法確認」其中一種）、依據在哪個檔案第幾行。
- 不要漏、不要把好幾項併成一項，危險度高的放前面，最多 {MAX_ITEMS} 項。結論裡沒提到的新問題不要加。
- {RISK}。

# 要清點的結論
{text}"""


def _items(user, d):
    """清點的討論 → [{text, state, note, n}]。最終答案是寫給人看的，格式不固定（實測一項都讀不到），所以另外請 AI 轉成 JSON。"""
    s, f = engine.Session.from_data(user, d, storage.with_device(storage.load_config(), d.get("device"))), d.get("final") or {}
    ai, model = s.cheap_ai()
    ask = f"""# 清點結果
{f.get('text') or ''}

# 各 AI 最後的提案（跟上面不一致時，以上面為準；用來補上檔案和行號）
{(f.get('detail') or '')[:8000]}

請把每一項轉成 JSON，最多 {MAX_ITEMS} 項，放不下時留危險度高的。state 只能是「已修好」「還沒修」「不成立」「無法確認」；text 寫問題是什麼，有檔案和行號就附在後面；risk 寫危險度的數字。{RISK}。只輸出：
```json
{{"items": [{{"state": "還沒修", "text": "問題（檔名:行號）", "risk": 2}}]}}
```"""
    who = [(ai, model), *((a, None) for a in s.ais() if a != ai)]
    for n, (ai, model) in enumerate(who, 1):   # 前面整場清點的額度已經花了：一個 AI 逾時或額度用完就換下一個，不要整個白做
        try:
            r = s.call(ai, "你負責把清點結果轉成 JSON，只轉格式，不可以改判或自己加項目。使用繁體中文。", ask, model_override=model, max_tokens=4000, timeout=120, effort="low")
            break
        except providers.ProviderError:
            if n == len(who) or _stop.is_set():
                raise
    s.save()
    got = engine.split_json(r["text"])[1].get("items")
    got = [x for x in got if isinstance(x, dict)] if isinstance(got, list) else []
    got.sort(key=lambda x: engine._num(x.get("risk"), 1, 5, 5))   # 危險度高的先修；一樣高的照 AI 排的順序
    return [{"text": " ".join(str(x.get("text") or "").split())[:400], "state": STATES[x["state"]], "note": "", "n": 0}
            for x in got if x.get("state") in STATES and x.get("text")][:MAX_ITEMS]


def _worth(user, d):
    """動手寫之前，請另一個 AI 判斷這個改進有沒有意義 → (有沒有, 類型, 改之前, 改之後, 理由)。
    問不到或沒照格式回答就放行：後面還有審查、測試和 _same 把關，不能因為這樣擋掉好的改進。"""
    s = engine.Session.from_data(user, d, storage.with_device(storage.load_config(), d.get("device")))
    on = s.ais()
    ai = next((a for a in on if a != "claude"), on[0])   # 通常由 Claude 提案和寫程式：換別人來判斷
    past = "\n".join(f"- {x[:160]}" for x in S["past"][-8:]) or "（還沒有）"
    try:
        r = s.call(ai, "你負責把關：判斷一個改進值不值得做。使用繁體中文，只輸出 JSON。", f"""「AI協作討論室」這個 App 打算做下面這個改進：
{((d.get('final') or {}).get('text') or '')[:4000]}

# 判斷標準
{WORTH}

# 之前做過的
{past}

照標準判斷，不要因為寫得很詳細就算有意義，也不要因為改動小就算沒意義。before 和 after 寫使用者會感覺到的差別，各 40 字內；寫不出差別就是沒有意義。只輸出：
```json
{{"worth": true, "kind": "錯誤／遺失資料／額度／安全／速度／好用 其中一種", "before": "改之前會怎樣", "after": "改之後會怎樣", "why": "一句話說明理由"}}
```""", max_tokens=800, timeout=240)
        s.save()
    except Exception:
        return True, "", "", "", ""
    j = engine.split_json(r["text"])[1]
    if not isinstance(j.get("worth"), bool):
        return True, "", "", "", ""
    kind, before, after, why = (" ".join(str(j.get(k) or "").split())[:120] for k in ("kind", "before", "after", "why"))
    return j["worth"] and bool(before and after and before != after), kind, before, after, why or "說不出改之前和改之後的差別"


def _same(rel):
    """這個檔案改了之後，實際的作用跟原本一樣：Python 只差註解、說明文字和排版，其他檔案只差空白和整行註解。"""
    def core(folder):
        try:
            with open(os.path.join(folder, rel), encoding="utf-8") as f:
                text = f.read()
        except (OSError, UnicodeDecodeError):
            return None
        if not rel.endswith(".py"):
            text = " ".join(" ".join(x for x in text.splitlines() if not x.strip().startswith("//")).split())
            return re.sub(r"\s*([(){};,])\s*", r"\1", text)   # 其他空白有意義：CSS 的 .a .b 和 .a.b 不一樣
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return None
        for n in ast.walk(tree):
            if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and ast.get_docstring(n, False) is not None:
                n.body = n.body[1:]
        return ast.dump(tree)
    a, b = core(GOOD), core(APP)
    return a is not None and a == b


def _stamp(hashes):
    return hashlib.sha1(json.dumps(hashes, sort_keys=True).encode()).hexdigest()


def _good_ok():
    """通過測試的版本還完整嗎：存到一半被關掉的話會少檔案，裝進去等於刪掉程式碼。舊紀錄沒有 good 就不檢查。"""
    return not S.get("good") or _stamp(_hashes(GOOD)) == S["good"]


def _topic(n, item=None):
    keep, room = [], PAST_CHARS   # 從最近的開始放，放不下的就不放：這份題目每個 AI 每次發言都要送
    for x in reversed(S["past"]):
        room -= len(x)
        if room < 0:
            break
        keep.insert(0, f"- {x}")
    past = "\n".join(keep) or "（還沒有）"
    pick = f"這一輪只處理下面這一項，不要順便改別的：\n「{item['text']}」" if item else (
        f"這一輪只選「一個」地方改：真的會發生的問題裡，危險度最高的先改；一樣高才選比較常碰到的。{RISK}。\n" + WORTH)
    none = ("看過程式後，如果這一項已經修好了、或根本不成立，就說明依據，並判斷為不需要寫程式，不要硬改。" if item else
            "找不到有意義的就直接說沒有，並判斷為不需要寫程式。說沒有完全沒關係，不要為了有東西交差硬找。")
    return f"""你們要改進的是「AI協作討論室」這個 App 自己的程式碼，也就是現在讓你們討論的這個程式。這是自動反覆改進的第 {n}/{S['rounds']} 輪。
{pick}
- 一定要看過程式才能提：說明什麼情況會發生、在哪個檔案第幾行、怎麼改。猜測、個人喜好、重新排版、單純重構都不算。
- 改動要小。不能拿掉現有的功能，不能放寬任何安全檢查，不能改 devmode.py、rsi.py、AGENTS.md。
- 改完 App 會自動跑全部測試，沒通過整輪作廢。測試檔由 App 保管，你們看不到也不能加：不要把「補測試」寫進改法，審查時也不能拿「沒有補測試」當退件理由。
- {none}

使用者最在意的：{S['focus'] or '（沒有特別指定）'}

之前已經處理過的（已改好的不要重複提；作廢的要換一種做法才可以再提；「做到一半」的問題還在，跟其他問題一起比危險度，輪到它時先解決當時的審查意見；「只討論過」的還沒寫程式，{"這次不要重複提，另外找" if S["talk"] else "值得改的話可以直接接著做"}）：
{past}"""


def _judge(user, sid, d):
    """寫完之後能不能留下：可以就回傳空字串，不行就回傳原因。測試沒過會請 AI 修一次。"""
    for retry in (True, False):
        c = d["code"]
        old, new = _hashes(GOOD), _hashes(APP)
        changed = [r for r in set(old) | set(new) if old.get(r) != new.get(r)]
        if c.get("status") != "approved":
            return d.get("limit_reason") or d.get("error") or "其他 AI 審查沒有通過"
        if not changed:
            return "沒有改到任何檔案"
        if all(_same(r) for r in changed):
            return "只改了註解或排版，實際作用跟原本一樣"
        if _stamp(new) in S["seen"]:
            return "改回了之前的版本，等於沒有改"
        if c.get("unseen"):
            return "有檔案太大，審查的 AI 沒有看到內容"
        if PROTECTED & {os.path.basename(r).lower() for r in changed}:
            return "改到了不能改的檔案"
        _phase("跑全部自動測試…")
        ok, out = _test()
        if ok:
            return ""
        if _stop.is_set() or not retry:
            break
        _phase("測試沒有通過，請 AI 修正一次…")
        engine.feedback(user, sid, "App 的自動測試沒有通過，請修正（測試檔不能改，也看不到；照錯誤訊息判斷）：\n" + out, fresh=False)
        d = _wait(user, sid)
        if _stop.is_set():
            break
    return "沒有通過自動測試"


def _left(ai, opts):
    """這個 AI 整次還能用幾 %；沒有設整次上限就是 100。"""
    return ((opts.get("totals") or {}).get(ai) or 100) - S["used"].get(ai, 0)


def _reason(why, opts):
    """停下的原因。引擎說的上限可能只是「整次還剩的那一點」，使用者沒設過那個數字 → 改說整次用完了。"""
    over = [a for a, t in (opts.get("totals") or {}).items() if _left(a, opts) < 1]
    if not over or (why and "分配給它的上限" not in why):
        return why
    return f"整次的額度上限用完了（{'、'.join(f'{providers.AI[a]['name']} 用了 {S['used'][a]:g}%，上限 {opts['totals'][a]:g}%' for a in over)}）" if why else ""


def _count(d):
    """把這一段（討論，或寫程式和審查）用掉的 % 加進整次的用量。"""
    for ai, v in ((d.get("quota") or {}).get("used") or {}).items():
        S["used"][ai] = round(S["used"].get(ai, 0) + max(0, v), 1)
    _save()


def _talk(user, parts, opts, topic):
    """讓 AI 們討論一次 → (最後的紀錄, 要整個停下來的原因)。整次上限用完的 AI 不參加。"""
    if _stop.is_set():   # 暫停中按停止：不要再開一場
        return None, "你按了停止"
    on = [p for p in parts if _left(p["ai"], opts) >= 1]
    if len(on) < 2:
        return None, _reason("分配給它的上限", opts) + "，剩下的 AI 不到 2 個"
    parts = [{**p, "cap_pct": min(p.get("cap_pct") or 5, _left(p["ai"], opts))} for p in on]
    sid = S["sid"] = engine.start(user, topic, APP, parts, {
        "clarify": False, "ask": False, "drop_on_limit": True, "max_rounds": 2, "device": opts.get("device"), "quota_mode": opts.get("quota_mode"), "token_budget": opts.get("token_budget")})
    _save()
    d = _wait(user, sid)
    _count(d)
    return d, "你按了停止" if _stop.is_set() else f"討論時出錯：{d['error']}" if d["status"] == "error" else _reason(d.get("limit_reason") or "", opts)


def _rounds(user, parts, opts, text):
    """一輪一輪跑，回傳停下來的原因。text：指定的那場討論的結論（空的 = 讓 AI 自己找）。"""
    if not S["rounds"]:
        return _check(user, parts, opts, text) or "清點完了，沒有改程式"
    ok, out = True, ""
    if not S["talk"]:   # 只討論：不會改程式，不用先跑測試
        _phase("先確認現在的版本能通過全部測試…")
        ok, out = _test()
    if _stop.is_set():
        return "你按了停止"
    if not ok:
        return f"現在的版本本來就沒有通過測試，所以沒有開始（沒有用到 AI 額度）：{out[-400:]}"
    end = _check(user, parts, opts, text) if text else ""
    if end:
        return end
    todo = [x for x in S["items"] if x["state"] == "open"]
    dull = 0
    for n in range(1, S["rounds"] + 1):
        if text and n > len(todo):
            return "清單上還沒修的都處理過了" if todo else "清單上沒有還沒修的項目"
        item = todo[n - 1] if text else None
        S["round"] = n
        _phase("AI 們正在確認這一項要怎麼修…" if item else "AI 們正在找最值得改的地方…")
        d, end = _talk(user, parts, opts, _topic(n, item))
        if end:
            return end
        sid = S["sid"]
        if d.get("needs_code") is False:
            if not item:
                return "AI 們找不到值得改的地方了"
            item.update(state="invalid", n=n, note="AI 們再看一次後，認為不用改")
            S["log"].append({"n": n, "ok": True, "skip": True, "what": item["text"], "why": item["note"], "sid": sid})
            _save()
            continue
        what = item["text"][:200] if item else " ".join(d["final"]["text"].split())[:200]
        gain = ""
        if not item:   # 使用者自己選的討論，要修什麼由使用者決定；AI 自己找的才要先判斷值不值得
            _phase("判斷這個改進有沒有意義…")
            worth, kind, before, after, why = _worth(user, d)
            if _stop.is_set():
                return "你按了停止"
            if not worth:
                dull += 1
                S["log"].append({"n": n, "ok": False, "dull": True, "what": what, "why": why, "sid": sid})
                S["past"] = (S["past"] + [f"沒有意義，沒有做（{why[:80]}）：{what}"])[-PAST:]
                _save()
                if dull >= DULL_STOP:
                    return f"連續 {dull} 輪都沒有找到有意義的改進，提早停下，不再花額度"
                continue
            gain = f"{kind}：{before} → {after}" if before else ""
        dull = 0
        if S["talk"]:
            if item:
                item.update(n=n, note="只討論了怎麼改，還沒寫程式")
            S["log"].append({"n": n, "ok": True, "talk": True, "what": what, "why": "只討論，沒有寫程式", "sid": sid, "gain": gain})
            S["past"] = (S["past"] + [f"只討論過：{what}"])[-PAST:]
            _save()
            continue
        everyone = [p["ai"] for p in d["participants"]]   # 討論時到「每輪上限」退出的，寫程式可以回來；用完「整次上限」的不行
        out = [a for a in everyone if _left(a, opts) < 1]
        on = sorted((a for a in everyone if a not in out), key=lambda a: a in (d.get("left") or {}))   # 由沒退出過的先寫
        if len(on) < 2:
            return _reason("分配給它的上限", opts) + "，剩下的 AI 不到 2 個"
        _phase("正在改程式、互相審查…")
        caps = {a: {"pct": max(0.5, min(((opts.get("code_caps") or {}).get(a) or {}).get("pct") or 10, _left(a, opts)))} for a in on}
        engine.start_coding(user, sid, APP, "claude" if "claude" in on and "claude" not in (d.get("left") or {}) else on[0], None, None, caps, skip=out)
        d = _wait(user, sid)
        why = "你按了停止" if _stop.is_set() else _judge(user, sid, d)
        if _stop.is_set():
            why = "你按了停止"
        if why:
            _copy(GOOD, APP)
        else:
            _keep_step(what, gain, sid)
            _copy(APP, GOOD)
            now = _hashes(GOOD)
            S["good"] = _stamp(now)
            S["seen"].append(S["good"])
            S["files"] = sorted(r for r in set(now) | set(S["base"]) if now.get(r) != S["base"].get(r))
        d = storage.load_debate(user["sub"], sid)
        _count(d)
        why, end = _reason(why, opts), "你按了停止" if _stop.is_set() else _reason(d.get("limit_reason") or "", opts)
        halt = bool(why and end)   # 按停止或額度到了：不是改不好，這一項還是「還沒修」，下次可以照樣再做
        if item:
            item.update(state="open" if halt else "failed" if why else "fixed", n=n, note=f"做到一半停下：{why}" if halt else why)
        S["log"].append({"n": n, "ok": not why, "halt": halt, "what": what, "why": why, "sid": sid, "gain": gain})
        notes = "；".join(t for m in d["messages"][max((i for i, m in enumerate(d["messages"]) if m["kind"] == "code"), default=0):]
                        if m["kind"] == "review" and not m.get("approve") for t in m.get("issues") or [])[:1200]
        S["past"] = (S["past"] + [f"{'做到一半' if halt else '作廢（' + why[:80] + '）' if why else '已改好'}：{what}"
                                  + (f"（還沒解決的審查意見：{notes}）" if why and notes else "")])[-PAST:]
        _save()
        if end:
            return end
    return f"{S['rounds']} 輪都跑完了"


def _check(user, parts, opts, text):
    """清點：那場討論列的每一項，現在的程式修好了沒有。要停下來就回傳原因。"""
    _phase("對照現在的程式，清點哪些修好了、哪些還沒…")
    d, end = _talk(user, parts, opts, _check_topic(text))
    if d is None or _stop.is_set() or d["status"] == "error":
        return end
    _phase("整理成清單…")
    S["items"] = _items(user, d)
    _save()
    return end or ("" if S["items"] else "AI 們沒有列出清單，沒辦法清點。可以再試一次，或換一場討論")


def start(user, parts, rounds, focus, opts):
    if not devmode.is_on():
        raise ValueError("要先開啟開發者模式")
    root = devmode.project_root()
    if not root or not os.path.isfile(os.path.join(root, "tests", "run.ps1")):
        raise ValueError("找不到 App 的原始碼或自動測試（tests\\run.ps1），沒辦法使用 RSI")
    parts = engine.validate_participants(parts)
    opts = dict(opts or {})
    given = opts.get("totals") if isinstance(opts.get("totals"), dict) else {}
    opts["totals"] = {p["ai"]: engine._num(given.get(p["ai"]), 1, 100, 100) for p in parts}
    src, text = str((opts or {}).get("source") or ""), ""
    if src:
        d = storage.load_debate(user["sub"], src) if src not in engine._running else None
        f = (d or {}).get("final") or {}
        text = "\n\n".join(x for x in (f.get("text"), f.get("unresolved"), f.get("detail")) if x)[:12000]
        if not text:
            raise ValueError("這場討論還沒有結論，不能用來改進 App")
        src = {"id": src, "topic": d["topic"][:80]}
    cfg = storage.load_config()
    missing = [providers.AI[p["ai"]]["name"] for p in parts if providers.configured(p["ai"], cfg) is False]
    if missing:
        raise ValueError(f"{'、'.join(missing)} 還沒連上（按 AI 卡片上的「登入」按鈕）")
    with _lock:
        _load()
        if S["on"]:
            raise ValueError("RSI 已經在跑了")
        S["on"] = True
    try:
        _stop.clear()
        keep = bool(S["files"]) and _hashes(os.path.join(root, "app")) == S["base"] and _good_ok()
        _prepare(root, keep)
        S.pop("undo", None)
        if not keep:
            S.update(files=[], steps=[], good="", base=_hashes(APP), seen=[_stamp(_hashes(APP))])
        rounds = 3 if rounds in (None, "") else int(rounds)
        S.update(paused=False, talk=bool(opts.get("talk")), round=0, rounds=max(0 if src else 1, min(rounds, MAX_ROUNDS)), sid="", source=src or None, items=[], focus=str(focus or "").strip()[:2000],
                 log=[], used={}, totals=opts["totals"], end="", phase="")
        _save()
    except BaseException:
        S["on"] = False
        raise

    def run():
        try:
            end = _rounds(user, parts, opts or {}, text)
        except Exception as e:
            end = f"發生錯誤：{e or type(e).__name__}"
        S.update(on=False, phase="", end=end)
        _save()
    threading.Thread(target=run, daemon=True).start()


def add(user, ai, pct):
    """跑到一半替一個 AI 加額度（負的就是降低）：正在跑的那一場和整次上限一起改，只加一邊會被另一邊擋住。"""
    pct = engine._num(pct, -100, 100, 0)
    if not status()["on"] or ai not in S["totals"] or not pct:
        raise ValueError("RSI 沒有在跑、這個 AI 沒有參加，或沒有填要加減多少")
    s = engine._running.get(S["sid"])
    if s and ai in s.all_ais() and s.data["stage"] in ("debate", "coding"):   # 兩步之間沒有討論在跑：只加整次上限，下一步就用得到
        engine.add_quota(user, S["sid"], ai, pct, 0)
    used = S["used"].get(ai, 0)
    S["totals"][ai] = min(100, round(max(max(S["totals"][ai], used) + pct, used, 0.5), 1))   # 最低降到已經用掉的
    _save()


def using(ai="", sid=""):
    """RSI 進行中，而且正在用這個 AI 或這場討論（兩步之間沒有討論在跑，也算）。"""
    s = status()
    return s["on"] and (ai in s["totals"] if ai else sid == s["sid"])


def pause(on):
    if not status()["on"]:
        raise ValueError("RSI 沒有在跑")
    S["paused"] = bool(on)
    _save()
    if S["sid"] in engine._running:   # 剛要開始的那一場，由 _wait 跟著暫停
        engine.pause(S["sid"], on)


def stop():
    _stop.set()
    S["paused"] = False
    if S.get("sid"):
        engine.stop(S["sid"])


def discard():
    with _lock:
        _load()
        if S["on"]:
            raise ValueError("RSI 還在跑，等它結束或先按停止")
        S.update(files=[], steps=[], end="已捨棄還沒安裝的改進")
        _save()


def _keep_step(what, gain, sid):
    """記下這一輪改之前和改之後的檔案，之後才能只挑幾項安裝。"""
    k, old, new = max((x["id"] for x in S["steps"]), default=0) + 1, _hashes(GOOD), _hashes(APP)
    files = sorted(r for r in set(old) | set(new) if old.get(r) != new.get(r))
    shutil.rmtree(os.path.join(STEPS, str(k)), ignore_errors=True)
    for side, root in (("a", GOOD), ("b", APP)):
        for r in files:
            _put_bytes(os.path.join(STEPS, str(k), side, r), _bytes(os.path.join(root, r)))
    S["steps"].append({"id": k, "what": what, "gain": gain, "sid": sid, "files": files})


def _bytes(path):
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        return f.read()


def _put_bytes(path, data):
    """先寫到旁邊再換上去，寫到一半中斷不會留下壞檔；None = 刪掉這個檔案。"""
    if data is None:
        if os.path.isfile(path):
            os.remove(path)
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".rsi", "wb") as f:
        f.write(data)
    storage._retry(lambda: os.replace(path + ".rsi", path))


def _merge(a, b, o):
    """把 a → b 的修改搬到 o 上面（o 也是從 a 改來的）。改到的地方連同上下各一行，在 o 裡要跟 a 一樣，不然回傳 None。"""
    if o == a or o == b:
        return True, b
    if None in (a, b, o):
        return False, None
    a, b, o = (x.splitlines(True) for x in (a, b, o))
    same = difflib.SequenceMatcher(None, a, o, False).get_matching_blocks()
    for tag, i1, i2, j1, j2 in reversed(difflib.SequenceMatcher(None, a, b, False).get_opcodes()):
        if tag != "equal":
            lo, hi = max(i1 - 1, 0), min(i2 + 1, len(a))
            at = next((m.b - m.a for m in same if m.a <= lo and hi <= m.a + m.size), None)
            if at is None:
                return False, None
            o[i1 + at:i2 + at] = b[j1:j2]
    return True, b"".join(o)


def _combine(src, picks):
    """只裝選的那幾項：從現在的程式開始，照順序加上去，再跑一次全部測試（這個組合之前沒有測過）。"""
    _prepare(devmode.project_root(), True)
    _copy(src, APP)
    for x in S["steps"]:
        for r in x["files"] if x["id"] in picks else ():
            a, b = (_bytes(os.path.join(STEPS, str(x["id"]), side, r)) for side in "ab")
            ok, new = _merge(a, b, _bytes(os.path.join(APP, r)))
            if not ok:
                raise ValueError(f"第 {x['id']} 項是接在你沒選的項目後面改的（{r}），要跟前面的一起選才能安裝")
            _put_bytes(os.path.join(APP, r), new)
    ok, out = _test()
    if _stop.is_set():
        raise ValueError("你按了停止，沒有安裝")
    if not ok:
        raise ValueError(f"你選的組合沒有通過自動測試，所以沒有安裝。可以改選全部，或換一種選法：{out[-300:]}")
    if engine._running:
        raise ValueError("測試的時候有討論或寫程式開始了，所以沒有安裝。等它結束再按一次")
    now = _hashes(APP)
    return sorted(r for r in set(now) | set(S["base"]) if now.get(r) != S["base"].get(r))


def apply(picks=None):
    """把通過測試的版本寫進真正的程式碼。picks：只裝這幾項（steps 的 id），None 或全選 = 全部。
    開始之後又被改過就不套用：測試的不是那個組合。回傳備份檔的位置。"""
    if not devmode.is_on():
        raise ValueError("要先開啟開發者模式")
    changed = "App 的程式碼在 RSI 開始之後又被改過，測試結果不算數，所以沒有安裝。請重新跑一次 RSI"
    with _lock:
        _load()
        if S["on"]:
            raise ValueError("RSI 還在跑，等它結束或先按停止")
        if not S["files"]:
            raise ValueError("沒有可以套用的改進")
        ids = [x["id"] for x in S["steps"]]
        picks = ids if picks is None else [k for k in ids if k in picks]
        if ids and not picks:
            raise ValueError("請至少選一項要安裝的改進")
        if picks == ids and not _good_ok():
            raise ValueError("通過測試的版本不完整（可能存到一半 App 就關了），所以沒有安裝。請重新跑一次 RSI")
        src = devmode.source_dir()
        if not src or _hashes(src) != S["base"]:
            raise ValueError(changed)
        _stop.clear()
        S.update(on=True, round=0, sid="", phase="測試你選的組合，通過才會安裝（約 1～2 分鐘）…" if picks != ids else "安裝中…")
    try:
        root, files = (GOOD, S["files"]) if picks == ids else (APP, _combine(src, picks))
        if _hashes(src) != S["base"]:   # 測試要一兩分鐘，期間可能又被改過
            raise ValueError(changed)
        bk = devmode.backup(src)
        old = {r: _bytes(os.path.join(src, r)) for r in files}
        S["undo"] = bk
        _save()
        try:
            for r in files:
                _put_bytes(os.path.join(src, r), _bytes(os.path.join(root, r)))
        except OSError as e:   # 裝到一半失敗：全部換回去，不能留下半新半舊的程式碼
            for r, b in old.items():
                if _bytes(os.path.join(src, r)) != b:
                    _put_bytes(os.path.join(src, r), b)
            del S["undo"]
            raise ValueError(f"檔案寫不進去（{e}），已換回原本的程式碼") from e
        del S["undo"]
        S.update(files=[], steps=[], end=f"已安裝{'' if picks == ids else '你選的 ' + str(len(picks)) + ' 項'}。原本的程式碼備份在 {bk}")
        return bk
    except Exception as e:
        S["end"] = f"沒有安裝：{e}"
        raise
    finally:
        S.update(on=False, phase="")
        _half()
        _save()
