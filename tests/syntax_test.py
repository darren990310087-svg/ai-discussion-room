import sys, os, tempfile, shutil, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import syntaxcheck as sc

ok = True
def check(name, cond, info=""):
    global ok
    ok &= bool(cond); print(("PASS " if cond else "FAIL ") + name, "" if cond else info)

d = tempfile.mkdtemp()
good = "<!DOCTYPE html><html><body><div id=a></div>\n<script>\n(()=>{\nconst el = document.getElementById(\"a\");\nif (!el) return;\nel.textContent = `ok ${1 + 1}`;\n})();\n</script>\n</body></html>\n"   # 原本借用的使用者檔案已不在，改用內建範例（同樣是頂層 return 的情境）
broken = good.replace("<script>\n(()=>{\n", "<script>\n", 1)
assert broken != good
files = {
    "good.html": good,
    "broken.html": broken,
    "ok.js": "const a = b?.c ?? 1;\nclass X { #p = 1; static s = 2 }\nasync function f(){ for await (const x of y) {} }\nreturn_is_not = 1;\n",
    "bad.js": "function f() {\n  let x = ;\n}\n",
    "mod.js": "import x from './x.js';\nexport const y = ;\n",
    "ok.py": "def f():\n    return 1\n",
    "bad.py": "def f(:\n    pass\n",
    "bad.json": '{"a": 1,}\n',
    "blob.html": '<html><body>\n<script type="application/json">{"a": }</script>\n<script src="x.js"></script>\n<script type="module">import a from "b"; const = 1</script>\n<script>\nconst ok = 1;\n</script>\n</body></html>',
    "breakout.html": "<script>\n} fetch('https://example.com'); document.title='RAN'; {\n</script>",
    "sub/../../escape.js": "x = ;",
}
for k, v in files.items():
    p = os.path.normpath(os.path.join(d, k))
    if not p.startswith(d):
        continue
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write(v)

t = time.time()
errs = sc.check(d, list(files))
print(f"{time.time() - t:.1f}s"); [print("  ", e) for e in errs]
by = lambda p: [e for e in errs if e["path"] == p]
check("good html passes", not by("good.html"))
b = by("broken.html")
check("broken html caught (Illegal return)", b and "return" in b[0]["msg"].lower(), b)
check("broken html line points at the return", b and broken.splitlines()[b[0]["line"] - 1].strip() == "if (!el) return;", b and broken.splitlines()[b[0]["line"] - 1])
check("modern js passes", not by("ok.js"), by("ok.js"))
bj = by("bad.js")
check("bad js caught on line 2", bj and bj[0]["line"] == 2, bj)
check("module js skipped", not by("mod.js"))
check("good py passes", not by("ok.py"))
check("bad py caught", by("bad.py") and by("bad.py")[0]["line"] == 1)
check("bad json caught", by("bad.json"))
bl = by("blob.html")
check("html json blob caught, module & src skipped", len(bl) == 1 and "JSON" in bl[0]["msg"] and bl[0]["line"] == 2, bl)
check("unbalanced-brace breakout reported as error", by("breakout.html"), by("breakout.html"))
check("path escape ignored", not by("sub/../../escape.js"))
check("describe", "第 2 行" in sc.describe(bj))

for n, t in {"r.js": 'var a = "R::R";', "c.html": "<!-- <script>old(</script> -->\n<script>var s = '<!--'; ok();</script>\n<script>bad(;</script>"}.items():
    with open(os.path.join(d, n), "w", encoding="utf-8") as f: f.write(t)
got = sc.check(d, ["r.js", "c.html"]); check("R::R in the code, script inside a comment", [(e["path"], e["line"]) for e in got] == [("c.html", 3)], got)

old = sc._browser; sc._browser = lambda: ""
check("no browser: js skipped, py still checked", [e["path"] for e in sc.check(d, ["bad.js", "bad.py"])] == ["bad.py"])
sc._browser = old
shutil.rmtree(d, ignore_errors=True)
print("ALL OK" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
