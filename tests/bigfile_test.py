import os, sys, tempfile
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"])
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import storage, engine
assert storage.APP_DIR.startswith(T)
U = {"sub": "t", "email": "", "name": "t", "picture": ""}; P = [{"ai": a, "role": "general"} for a in ("claude", "gpt", "gemini")]
def sess(*texts):
    fs = []
    for i, t in enumerate(texts):
        p = os.path.join(T, f"f{i}.html"); open(p, "w", encoding="utf-8").write(t); fs.append({"name": f"f{i}.html", "path": p})
    return engine.Session(U, "審查", "", P, {"files": engine.load_attachments(fs)}, storage.load_config())
big = "<html>" + "配" * 150_000 + "結尾標記</html>"
s = sess(big, "小檔案內容", "另一個"); s.data["stage"] = "analysis"; c = s.context()
assert "結尾標記" not in c and "不要請使用者重貼" in c and "150,0" in c and len(c) < 26_000
s.data["stage"] = "debate"; c = s.context(); assert "結尾標記</html>" in c and "小檔案內容" in c and "另一個" in c and "太長" not in c and "先給前" not in c
assert s.patience() == 180 and sess("短").patience() == 90 and sess("短").patience("grok") == 180; print("PASS full file")
s = sess("a" * 250_000); s.data["stage"] = "debate"; assert s.data["files"][0]["truncated"] and "前 200,000 字" in s.context(); print("PASS over cap told")
s = sess("a" * 190_000, "b" * 190_000); s.data["stage"] = "debate"; assert len(s.context()) < 202_000 and s.context().count("前 100,000 字") == 2; print("PASS shared")
# 寫程式：Claude 自己讀檔；其他 AI 拿到完整內容；沒寫完的大檔案不覆蓋
d = os.path.join(T, "proj"); os.mkdir(d); open(os.path.join(d, "f0.html"), "w", encoding="utf-8").write(big)
s = sess(big); s.data.update(stage="coding", code={"writer": "claude", "folder": d}); s.refresh_attachments(d)
assert "要看請直接讀那個檔案" in s.context() and len(s.context()) < 1000; s.data["code"]["writer"] = "gpt"; assert "結尾標記" in s.context()
no = []; assert engine.apply_file_blocks(d, "<<<FILE f0.html>>>\n<html>其餘省略\n<<<END>>>\n<<<FILE new.html>>>\nx\n<<<END>>>", no) == ["new.html"] and no == ["f0.html"]
assert open(os.path.join(d, "f0.html"), encoding="utf-8").read() == big
assert engine.apply_file_blocks(d, f"<<<FILE f0.html>>>\n{big}改\n<<<END>>>", no) == ["f0.html"]; assert engine.apply_file_blocks(d, "<<<FILE g.txt>>>\n<<<END>>x\n1\n<<<END>>\n說明", no) == ["g.txt"] and "<<<END>>x" in open(os.path.join(d, "g.txt"), encoding="utf-8").read()   # 結尾少一個 >
assert not engine.apply_file_blocks(d, "<<<FILE h.txt>>>\n沒寫完", no); print("PASS write guard")
F = "```"; doc = f"# 說明\n{F}bash\npy a.py\n{F}\n"   # 說明文件結尾的程式碼區塊要留著；AI 把整個檔案包起來、或多寫一個結尾的才拆
for sent, want in ((doc, doc), (f"{F}markdown\n{doc}{F}\n", doc), (f"{F}python\na = 1\n{F}\n", "a = 1\n"), (f"a = 1\n{F}\n", "a = 1\n")):
    engine.apply_file_blocks(d, f"<<<FILE r.md>>>\n{sent}<<<END>>>"); got = open(os.path.join(d, "r.md"), encoding="utf-8").read(); assert got == want, (sent, got)
    os.remove(os.path.join(d, "r.md"))
print("PASS document keeps its last code fence")
import ctypes   # 一個檔案被別的程式整個鎖住（例如 Excel）：其他的照寫，鎖住的要列出來
block = lambda n, t: f"<<<FILE {n}>>>\n{t}\n<<<END>>>\n"; rd = lambda n: open(os.path.join(d, n), "rb").read(); K = ctypes.windll.kernel32; K.CreateFileW.restype = ctypes.c_void_p
for n in "abc": open(os.path.join(d, n + ".csv"), "w").write("old")
h = K.CreateFileW(os.path.join(d, "b.csv"), 0x80000000, 0, None, 3, 0, None); bad = []
try: got = engine.apply_file_blocks(d, "".join(block(n + ".csv", "new") for n in "abc"), failed=bad)
finally: K.CloseHandle(ctypes.c_void_p(h))
assert got == ["a.csv", "c.csv"] and bad == ["b.csv"] and rd("b.csv") == b"old" and rd("c.csv").strip() == b"new", (got, bad); print("PASS one locked file does not stop the others")
# Windows 腳本第一次有中文：PowerShell 要 BOM；寫了 chcp 65001 的批次檔要 UTF-8 加 CRLF（用 LF 會壞）
engine.apply_file_blocks(d, block("n.ps1", "echo 中文") + block("n.bat", "chcp 65001 >nul\necho 中文") + block("n.py", "x = '中文'"))
assert rd("n.ps1")[:3] == b"\xef\xbb\xbf" and rd("n.bat") == "chcp 65001 >nul\r\necho 中文\r\n".encode() and rd("n.py") == "x = '中文'\n".encode(); print("PASS script encoding")
print("ALL OK")
