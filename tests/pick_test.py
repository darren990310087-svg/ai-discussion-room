"""像人一樣選：數有多少人用哪一種，再由兩個 AI 判斷合不合理；要跑程式才有內容的網頁，用瀏覽器打開，但連不到這台電腦。AI 都是假的。"""
import json, os, socket, sys, tempfile, threading
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"]); sys.path.insert(0, r"C:\ciaude\AI討論\app")
import bulk, engine as e, providers, storage, websearch
assert storage.APP_DIR.startswith(T)

# 1 計畫：pick 只收真的有的欄位，只有上網查的才有；存起來再讀回來還在
P = lambda **k: {"name": "builds", "title": "配裝", "from": "web", "fields": [["mod", "模組"], ["set", "套裝"], ["dmg", "傷害"]], **k}
[st] = bulk.clean_plan({"sets": [P(pick=["mod", "set", "nope", 5], names="weapons")]}, {}); assert st["pick"] == ["mod", "set"] and st["names"] == [] and bulk.clean_plan({"sets": [P(pick="mod")]}, {})[0]["pick"] == []

# 2 數人數：每個網頁算一份，同一頁不重複算；先放最多人用的那幾個
st.update(names=["冰槍", "火槍", "水槍"], listed=True); url = lambda i: f"https://b.net/builds/{i}"
def share(name, f, n, *items): [bulk.add(st, name, f, x, url(f"{name}{i}"), "web") for i in n for x in items]
share("冰槍", "mod", range(6), "寒爆", "全能"); share("冰槍", "mod", range(6, 8), "寒爆", "爆頭"); share("冰槍", "mod", [0], "寒爆"); bulk.add(st, "冰槍", "mod", "AI 猜的", url(99), "maybe")
n, items, size, whole = bulk.votes(st, "冰槍", "mod"); assert (n, size, [(v, len(u)) for v, u in items]) == (8, 2, [("寒爆", 8), ("全能", 6), ("爆頭", 2)]) and whole[0] == ("寒爆、全能", 6), (n, size, items, whole)
got = bulk.grade(st)[0]["冰槍"]["mod"]; assert got[0][0] == "寒爆、全能" and got[0][1] >= bulk.PASS and got[1][:2] == ("爆頭", 25) and "mod" not in bulk.doubts(st, ["冰槍"])["冰槍"], got
share("火槍", "mod", range(2), "燃燒"); assert "mod" in bulk.doubts(st, ["火槍"])["火槍"] and bulk.table(st)[1]["_maybe"] == ["mod"], "只看到兩份就說是多數人"

# 3 合理性：兩個 AI 選的差不多才算；比較少人用但更合理的可以贏；看法不同就放最多人用的，標待確認；又查到新的要重新判斷
[(name, f, options, say)] = bulk.weigh(st); assert (name, f, options) == ("冰槍", "mod", ["寒爆", "全能", "爆頭"]) and "75%" in say and "寒爆、全能（6 份）" in say, say
assert bulk.choose(st, name, f, options, [([1, 3], "爆頭才吃得到寒爆的加成"), ([3, 1, 9, "x"], "同")]) and bulk.weigh(st) == []
row = bulk.table(st)[0]; assert row["mod"] == "寒爆、爆頭" and row["_maybe"] == [] and "看到 8 份" in row["_why"]["mod"] and "爆頭 25% 的人用" in row["_why"]["mod"] and "爆頭才吃得到" in row["_why"]["mod"] and row["_other"]["mod"] == ["全能（75%）"], row
assert not bulk.choose(st, name, f, options, [([2], "a"), ([3], "b")]); row = bulk.table(st)[0]; assert row["mod"] == "寒爆、全能" and row["_maybe"] == ["mod"], row
assert not bulk.choose(st, name, f, options, [([1, 2], "只有一個 AI")]) and not bulk.choose(st, name, f, options, [([], ""), ([99], "")])
share("冰槍", "mod", [20], "寒爆", "全能"); assert [x[0] for x in bulk.weigh(st)] == ["冰槍"]

# 4 有標準答案、但查到的互相矛盾：兩個 AI 都選同一個就先用，還是「待確認」，不會變成已確認；不同就留空
for u, v in (("https://a.org/1", "120"), ("https://c.org/1", "1200")): bulk.add(st, "水槍", "dmg", v, u, "web")
assert "水槍" not in {r["name"] for r in bulk.table(st)}; x = next(x for x in bulk.weigh(st) if x[0] == "水槍"); k = x[2].index("120") + 1
assert bulk.choose(st, *x[:3], [([k], "1200 多打一個零"), ([k], "")]); r = next(r for r in bulk.table(st) if r["name"] == "水槍"); assert r["dmg"] == "120" and r["_maybe"] == ["dmg"] and r["_why"] == {"dmg": "1200 多打一個零"}, r
assert "dmg" in bulk.doubts(st, ["水槍"])["水槍"] and not bulk.choose(st, *x[:3], [([1], ""), ([2], "")]) and "水槍" not in {r["name"] for r in bulk.table(st)}
bulk.add(st, "冰槍", "mod", "別的", "https://game.com/1", "official"); assert not bulk.wrong_official(st, "冰槍", "mod", bulk.grade(st)[0]["冰槍"]["mod"])
back = bulk.saved({"at": 1, "sets": [{**st, "official": []}]})["sets"][0]; assert back["pick"] == ["mod", "set"] and bulk.votes(back, "冰槍", "mod")[0] == bulk.votes(st, "冰槍", "mod")[0]
d = os.path.join(T, "out"); os.makedirs(d); s = open(os.path.join(d, bulk.report(d, [st])), encoding="utf-8-sig").read(); assert "看多少人用再判斷合不合理" in s or "AI 的判斷不同" in s; print("PASS popular and reasonable")

# 5 流程：兩個 AI 各問一次、不上網；有人沒答就下次再問；看得到同一個東西的其他資料
class S(e.Session):
    def __init__(self, st): self.data = {"code": {"data": [st]}, "messages": [], "participants": ["claude", "gpt"]}; self.stop_flag, self.asked = threading.Event(), []
    ais = lambda self: ["claude", "gpt"]; spare = lambda self, part=1: []; set_phase = lambda self, *a: None; save = lambda self: None
    add = lambda self, **m: self.data["messages"].append(m)
    def fan(self, jobs, web=True): self.asked.append((jobs, web)); return [ANS(ai, q) for ai, q in jobs]
bulk.add(st, "冰槍", "dmg", "50", "https://a.org/2", "web"); st["chose"] = {}
ANS = lambda ai, q: {"rows": [{"id": i, "use": [1, 2], "why": "搭得起來"} for i in range(1, 9)]} if ai == "claude" else None
s = S(st); assert not s.weigh_data() and not st["chose"] and len(s.asked) == 1 and s.asked[0][1] is False and [a for a, _ in s.asked[0][0]] == ["claude", "gpt"] and "傷害：50" in s.asked[0][0][0][1], s.asked
ANS = lambda ai, q: {"rows": [{"id": i, "use": [1, 2] if "模組" in q.split(f"\n{i}. ")[1].split("\n")[0] else [1], "why": "搭得起來"} for i in range(1, q.count("看到") and 3)]}
s = S(st); assert s.weigh_data() and st["chose"]["冰槍"]["mod"]["sure"] and "兩個 AI 看過多少人用" in s.data["messages"][-1]["body"] and not S(st).weigh_data(), (st["chose"], s.data["messages"])
# 一頁是一整套：每一樣各算一票，網頁上沒有寫的不算
page = "配裝 冰槍 主武器" + "說明" * 900 + "套裝 救世主 3 件 暗黑共鳴 3 件"; websearch.open_pages = lambda us: {u: (page, "") for u in us}; st["rows"].pop("冰槍")
e.Session.evidence(s, st, st["names"], [{"rows": [{"name": "冰槍", "source": url(1), "set": ["救世主", "暗黑共鳴", "編的"], "mod": "沒寫"}, {"name": "火槍", "source": url(1), "set": ["救世主"]}]}])
assert [v for v, *_ in st["rows"]["冰槍"]["set"]] == ["救世主", "暗黑共鳴"] and "mod" not in st["rows"]["冰槍"] and "set" not in st["rows"]["火槍"], st["rows"]
assert "配裝的模組、配裝的套裝" in bulk.pick_rule([st]) and bulk.pick_rule([{**st, "pick": []}]) == "" == bulk.pick_find([{**st, "pick": []}]); print("PASS judged by two AIs")

# 6 要跑程式才有內容的網頁：看得到的字太少才用瀏覽器；一次最多 8 頁；瀏覽器連不到這台電腦和家裡的網路
import importlib; importlib.reload(websearch); ran = []
thin, full = ("要開啟 JavaScript", "<script src=a.js>"), ("字" * 600, "<script>")
websearch._open_page = lambda u: full if "full" in u else ("短", "沒有程式") if "plain" in u else thin
websearch._run_page = lambda u: ran.append(u) or ("" if "bad" in u else "<p>" + "配裝 " * 300 + "</p><script>x</script><a href=/b>更多</a>")
got = websearch.open_pages(["https://a.tw/full", "https://a.tw/plain", "https://a.tw/bad", *(f"https://a.tw/{i}" for i in range(12))])
assert len(ran) == websearch.MAX_RUNS == 8 and not any("full" in u or "plain" in u for u in ran) and got["https://a.tw/bad"] == thin and "配裝 配裝" in got["https://a.tw/0"][0] and "href=/b" in got["https://a.tw/0"][1] and "x" not in got["https://a.tw/0"][0], ran
importlib.reload(websearch); assert websearch._run_page("http://a.tw/") == "" == websearch._run_page("file:///C:/Windows/win.ini")
assert [bulk.vague(x) for x in ("武器傷害向", "換彈方向", "東北向", "單向", "救世主", "KAM - Abyss Glance")] == [True, True, False, False, False, False]
tries, once = [], websearch._run_once; websearch._run_once = lambda u, ms, secs: tries.append(ms) or ("" if ms == 3000 and "slow" in u else "<p>" + "字" * 600)
assert len(websearch._run_page("https://a.tw/slow")) > 600 and len(tries) == 2 and websearch._run_page("https://a.tw/ok") and len(tries) == 3; websearch._run_once = once   # 第一次是空的才再開一次
home = socket.create_server(("127.0.0.1", 0)); home.settimeout(.5)
def through(line):
    with websearch._Tunnels(("127.0.0.1", 0), websearch._Tunnel) as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        with socket.create_connection(srv.server_address, 5) as c: c.sendall(line.encode() + b"\r\n\r\n"); out = c.recv(100)
        srv.shutdown(); return out
for x in (f"CONNECT 127.0.0.1:{home.getsockname()[1]} HTTP/1.1", "CONNECT localhost:443 HTTP/1.1", "CONNECT 192.168.1.1:443 HTTP/1.1", "CONNECT [::1]:443 HTTP/1.1", "GET http://127.0.0.1/ HTTP/1.1", "亂寫".encode().decode("latin-1")): assert b"403" in through(x), x
try: home.accept(); assert 0, "連到這台電腦了"
except TimeoutError: pass
print("PASS browser pages, no local access"); print("ALL OK")
