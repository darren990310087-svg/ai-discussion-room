"""第 11 筆起的紀錄自動封存、點了可以取消封存；內容不能少、正在用的不能動。"""
import json, os, sys, tempfile, threading
T = tempfile.mkdtemp(); os.environ["APPDATA"] = T; sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine, storage as s
D = s.user_dir("a"); files = lambda: sorted(os.listdir(D)); ids = lambda rows, old: [r["id"] for r in rows if r["archived"] == old]
def put(n, status="limit", **k): d = {"id": f"d{n:02}", "topic": f"題目{n}\n第二行", "status": status, "stage": "done", "created": n, "messages": [{"body": "內容" * 500}], **k}; s.save_debate("a", d); return d
made = {n: put(n) for n in range(1, 15)}   # 14 最新
assert ids(s.archive_old("a"), True) == ["d04", "d03", "d02", "d01"] and files().count("d04.arc") == 1 and "d04.json" not in files() and "d05.json" in files(), files()
rows = s.list_debates("a"); assert len(rows) == 14 and rows[-1]["topic"] == made[1]["topic"] and ids(rows, True) == ["d04", "d03", "d02", "d01"]
assert all(s.load_debate("a", f"d{n:02}") == d for n, d in made.items()) and engine.export({"sub": "a"}, "d01")["topic"] == made[1]["topic"]; print("PASS 11th on archived, still readable")
assert os.path.getsize(os.path.join(D, "d04.arc")) < os.path.getsize(os.path.join(D, "d05.json")) / 4

s.unarchive("a", "d02"); rows = s.archive_old("a"); assert rows[0]["id"] == "d02" and not rows[0]["archived"] and ids(rows, True) == ["d05", "d04", "d03", "d01"] and "d02.arc" not in files(), rows
got = s.load_debate("a", "d02"); got.pop("kept"); assert got == made[2]; print("PASS unarchive goes to the top and stays")

for n, k in ((20, {"status": "running"}), (21, {"status": "waiting"}), (22, {"stage": "coding"}), (23, {})): put(n, **{**k, "created": -n})
left = ids(s.archive_old("a", {"d23"}), False); assert {"d20", "d21", "d22", "d23"} <= set(left) and len(left) == 10 and left[0] == "d02", left   # 最舊的 4 筆不能封存：改封存別的，清單還是 10 筆
put(24, created=-30); assert ids(s.archive_old("a"), True)[-1] == "d24" and len(ids(s.list_debates("a"), False)) == 10; print("PASS records in use are left alone, still ten")
open(os.path.join(D, "bad.json"), "w").write("{壞"); os.utime(os.path.join(D, "bad.json"), (1, 1)); s.archive_old("a"); assert "bad.json" in files()
open(os.path.join(D, "bad2.arc"), "wb").write(b"\x00\xff"); assert any(r["id"] == "bad2" and "讀不到" in r["topic"] for r in s.list_debates("a"))
try: s.load_debate("a", "bad2"); raise SystemExit("FAIL")
except ValueError as e: assert "壞掉" in str(e)
s.delete_debate("a", "bad2"); s.delete_debate("a", "d01"); assert not {"bad2.arc", "d01.arc"} & set(files()) and s.load_debate("a", "d01") is None; print("PASS broken files kept visible, delete works")

put(4, extra=1); assert "d04.arc" not in files() and s.load_debate("a", "d04")["extra"] == 1   # 封存後又存檔：以新的為準
open(os.path.join(D, "d04.arc"), "wb").write(b"old"); assert [r["id"] for r in s.list_debates("a")].count("d04") == 1 and s.load_debate("a", "d04")["extra"] == 1; print("PASS newest copy wins")

errs, stop = [], threading.Event()   # 封存、取消封存、讀取同時發生：不能有一刻找不到
def rd():
    while not stop.is_set():
        try: assert s.load_debate("a", "d03"), "不見了"; s.archive_old("a")
        except Exception as e: errs.append(repr(e))
th = [threading.Thread(target=rd) for _ in range(3)]; [t.start() for t in th]
for _ in range(60): put(3)
stop.set(); [t.join() for t in th]; assert not errs, errs[:3]; print("PASS safe while reading")
