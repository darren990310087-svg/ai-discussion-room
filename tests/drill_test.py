"""多個 AI 演練時找到的問題：惡意的討論檔、附加檔、網頁，暫停和停止的時機，用別的寫法指同一場討論。用假 AI，不上網。"""
import io, json, os, socket, sys, tempfile, threading, time, tracemalloc, zipfile
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"])
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import engine as e, providers as p, storage, websearch as ws
assert storage.APP_DIR.startswith(T)
p.configured = lambda *a: True; p.quota_left = lambda *a, **k: None
U = {"sub": "d", "email": "", "name": "t", "picture": ""}
def wait(i):
    while i in e._running or i in e._settling: time.sleep(.02)
    return storage.load_debate("d", i)
def fails(f, word=""):
    try: f()
    except ValueError as x: assert word in str(x), x; return
    raise SystemExit("沒有擋下來：" + word)

# 1. 惡意或壞掉的討論檔：擋在門口，不能讓整個歷史清單打不開，也不能留下打不開的紀錄
good = {"id": "1" * 12, "topic": "好的", "created": 1.0, "stage": "done", "status": "consensus", "participants": [{"ai": "claude"}], "usage": {}, "messages": []}
def put(**kw):
    x = os.path.join(T, "in.json")
    with open(x, "w", encoding="utf-8") as f: f.write(json.dumps({**good, **kw}).replace('"BIG"', "1e999"))
    return x
say = {"kind": "debate", "agent": "claude", "round": 1, "proposal": "p", "stance": "open", "body": "b"}
assert e.import_file(U, put())
for n, kw in enumerate(({"created": float("nan")}, {"created": "BIG"}, {"usage": {"claude": {"in": float("inf")}}}, {"stage": "debate", "status": "running", "messages": [{k: v for k, v in say.items() if k != "proposal"}]}, {"messages": [{**say, "proposal": None}]})):
    fails(lambda: e.import_file(U, put(id=str(n + 2) * 12, **kw)), "in.json")
assert e.import_file(U, put(id="9" * 12, stage="coding")) and storage.load_debate("d", "9" * 12)["stage"] == "done"
assert "NaN" not in json.dumps(storage.list_debates("d")) and len(storage.list_debates("d")) == 2; print("PASS bad debate files")

# 2. 同一場討論換個寫法（大寫、前面加資料夾）：不能繞過「正在進行中」的檢查
a = "ab12cd34ef56"; assert e.import_file(U, put(id=a)) and storage.load_debate("d", a)
for x in (a.upper(), "z\\" + a, "z/" + a, "..\\debates\\" + a, a + " ", a + "."): assert storage.load_debate("d", x) is None, x
print("PASS one name per debate")

# 3. 很小的 Excel，每一格都指到同一段很長的文字：不能吃光記憶體
def xlsx(cells, shared):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for k, v in {"xl/workbook.xml": '<workbook xmlns:r="urn:r"><sheets><sheet name="s" r:id="r1"/></sheets></workbook>', "xl/_rels/workbook.xml.rels": '<R><Relationship Id="r1" Type="x/worksheet" Target="s.xml"/></R>',
                     "xl/sharedStrings.xml": f"<sst><si><t>{shared}</t></si></sst>", "xl/s.xml": "<w><row r='1'>" + "<c t='s'><v>0</v></c>" * cells + "</row></w>"}.items(): z.writestr(k, v)
    x = os.path.join(T, "b.xlsx"); open(x, "wb").write(b.getvalue()); return x
t0 = time.time(); tracemalloc.start(); r = e.load_attachments([{"name": "b.xlsx", "path": xlsx(400, "a " * 500_000)}])[0]; peak = tracemalloc.get_traced_memory()[1]; tracemalloc.stop()
assert peak < 100_000_000 and time.time() - t0 < 15 and (r.get("content") or r.get("skipped")), (peak, time.time() - t0)
r = e.load_attachments([{"name": "b.xlsx", "path": xlsx(400, "鯨")}])[0]; assert r["content"].count("鯨") == 400; print("PASS small file, huge text")

# 4. AI 引用到惡意網頁：轉址頁塞垃圾、標頭慢慢回、用極慢的編碼，都要準時結束
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        try:
            if self.path == "/redir":
                self.wfile.write(b"HTTP/1.1 302 Found\r\nLocation: /end\r\nContent-Type: text/html\r\n\r\n")
                for _ in range(100): self.wfile.write(b"a" * 1_000_000)
            elif self.path == "/slow":
                self.wfile.write(b"HTTP/1.1 200 OK\r\nX: ")
                for _ in range(20): self.wfile.write(b"a"); time.sleep(1)
            else:
                self.send_response(200); self.send_header("Content-Type", "text/html" + ("; charset=punycode" if self.path == "/puny" else "")); self.end_headers(); self.wfile.write(b"a-" + b"b" * 300_000 if self.path == "/puny" else "到了".encode())
        except OSError: pass
s = ThreadingHTTPServer(("127.0.0.1", 0), H); s.daemon_threads = True; threading.Thread(target=s.serve_forever, daemon=True).start()
ws._connect = lambda addr, timeout=None, source=None: socket.create_connection(("127.0.0.1", s.server_address[1]), timeout)
tracemalloc.start(); t0 = time.time(); got = ws._open_page("http://a.test/redir"); peak = tracemalloc.get_traced_memory()[1]; tracemalloc.stop(); assert "到了" in got[0] and peak < 20_000_000, (got, peak)
t0 = time.time(); assert ws._open_page("http://a.test/puny") and time.time() - t0 < 5
ws.PAGE_SECS = .1; t0 = time.time(); got = ws.open_pages(["http://a.test/slow", "http://a.test/end"]); assert got["http://a.test/slow"] is None and "到了" in got["http://a.test/end"][0] and time.time() - t0 < 12, (got, time.time() - t0); print("PASS hostile pages")

# 5. 正要整理答案時按暫停：再按停止要照樣整理；結束後再接著用這筆紀錄，不能還是暫停的（RSI 就是這樣永遠卡住）
for button in ("stop", "resume"):
    n, calls = [0], []
    def fake(ai, system, prompt, cfg, **k):
        if "會議書記" in system: calls.append(1); return {"text": "【答案】\n整理好的\n需要寫程式：否", "in": 1, "out": 1, "cost": 0}
        n[0] += 1
        if n[0] == 3: e.pause(next(iter(e._running)), True)
        return {"text": '同意\n```json\n{"stance":"agree","proposal":"原始"}\n```', "in": 1, "out": 1, "cost": 0}
    p.call = fake; i = e.start(U, "題目", "", [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": False, "max_rounds": 2})
    while n[0] < 3: time.sleep(.02)
    time.sleep(.6); assert i in e._running and not calls
    e.stop(i) if button == "stop" else e.pause(i, False)
    d = wait(i); assert calls == [1] and "整理好的" in d["final"]["text"] and "失敗" not in str(d["final"].get("note")), (button, d["final"])
d["paused"] = True; assert e.Session.from_data(U, d, storage.load_config()).data["paused"] is False; print("PASS pause while closing")

# 6. 刪除和「繼續」同時按：刪掉的不能又出現
e._busy[i] = 1; fails(lambda: e.delete(U, i), "稍等"); e._busy.clear(); e.delete(U, i); assert storage.load_debate("d", i) is None and not e._busy
print("PASS delete\nALL OK")
