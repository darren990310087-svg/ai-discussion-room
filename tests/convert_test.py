"""附加檔轉成文字、以前的討論只取重點。"""
import io, json, os, sys, tempfile, zipfile
T = tempfile.mkdtemp(); os.environ["APPDATA"] = T; sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import convert as c, engine as e, gate, office, storage
def raises(f, word):
    try: f()
    except ValueError as x: assert word in str(x), x; return True
    raise SystemExit("沒有擋下來：" + word)
def pack(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z: [z.writestr(k, v) for k, v in files.items()]
    return b.getvalue()

# Excel：日期、百分比、公式、空格、隱藏的工作表都不能變成看不懂的數字
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"; N = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
sheet = f'<worksheet {N}><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="C1" t="s"><v>1</v></c></row><row r="3"><c r="A3" s="1"><v>45292</v></c><c r="B3" s="2"><v>0.125</v></c><c r="C3"><v>0.30000000000000004</v></c><c r="D3" t="b"><v>1</v></c><c r="E3"><f>SUM(A1)</f></c><c r="F3" s="3"><v>1.5</v></c><c r="G3" s="4"><v>1234.5</v></c><c r="H3" t="e"><v>#DIV/0!</v></c><c r="I3" t="inlineStr"><is><t>內 文</t></is></c><c r="J3" s="5"><v>45292.75</v></c><c r="K3"><v>12345678901234567</v></c></row></sheetData></worksheet>'
book = {"xl/workbook.xml": f'<workbook {N} xmlns:r="{R}"><sheets><sheet name="一月" sheetId="1" r:id="rId1"/><sheet name="舊的" sheetId="2" state="hidden" r:id="rId2"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{R}/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="{R}/worksheet" Target="/xl/worksheets/sheet2.xml"/></Relationships>',
        "xl/sharedStrings.xml": f'<sst {N}><si><t>日期</t></si><si><r><t>金</t></r><r><t>額</t></r><rPh><t>ㄐㄧㄣ</t></rPh></si></sst>', "xl/media/image1.png": b"x",
        "xl/styles.xml": f'<styleSheet {N}><numFmts><numFmt numFmtId="170" formatCode="[h]:mm"/><numFmt numFmtId="171" formatCode="&quot;hydro&quot;#,##0.0_);[Red](#)"/></numFmts><cellXfs><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="10"/><xf numFmtId="170"/><xf numFmtId="171"/><xf numFmtId="22"/></cellXfs></styleSheet>',
        "xl/worksheets/sheet1.xml": sheet, "xl/worksheets/sheet2.xml": f'<worksheet {N}><sheetData/></worksheet>'}
x = c.to_text("帳.XLSX", pack(book))
assert "1\t日期\t\t金額\n" in x and "3\t2024-01-01\t12.5%\t0.3\tTRUE\t=SUM(A1)\t36:00:00\t1234.5\t#DIV/0!\t內 文\t2024-01-01 18:00:00\t12345678901234567" in x and "舊的（隱藏）" in x and "1 個圖片" in x, x
assert c._number("59", "date", False) == "1900-02-28" and c._number("0.5", "date", False) == "12:00:00" and c._number("0", "date", True) == "1904-01-01"; print("PASS xlsx")

# Word / PowerPoint：用 App 自己做的檔案
pic = os.path.join(T, "p.png"); open(pic, "wb").write(b"\x89PNG\r\n\x1a\n" + bytes(8) + b"\x00\x00\x00\x02\x00\x00\x00\x01" + bytes(9))
deck = office.clean_deck({"title": "總標題", "pages": [{"title": "第一章", "points": ["重點：說明一", "其次：說明二"], "text": "這是講稿段落", "image": "流程圖"}]}); des = office.clean_design({"pages": ["image_right"]}, deck)
office.docx(os.path.join(T, "a.docx"), deck, des, {0: pic}); office.pptx(os.path.join(T, "a.pptx"), deck, des, {0: pic}); read = lambda n: open(os.path.join(T, n), "rb").read()
w = c.to_text("a.docx", read("a.docx")); assert "# 第一章\n這是講稿段落\n- 重點：說明一\n- 其次：說明二\n〔圖片：流程圖〕" in w and "1 個圖片" in w, w
s = c.to_text("a.pptx", read("a.pptx")); assert "## 第 2 頁\n" in s and "字34] 第一章" in s and "〔圖片：流程圖〕" in s and "（備忘稿）\n這是講稿段落" in s, s
left = lambda word: int(next(l for l in s.splitlines() if word in l).split("左")[1].split()[0]); assert left("說明一") < 20 < 45 < left("〔圖片：流程圖"), s   # 排版要留著：左文右圖
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:mc="m"'
d = c.to_text("b.docx", pack({"word/document.xml": f'<w:document {W}><w:body><w:p><w:r><w:t>留</w:t></w:r><w:del><w:r><w:delText>刪掉</w:delText></w:r></w:del><w:moveFrom><w:r><w:t>搬走</w:t></w:r></w:moveFrom><w:ins><w:r><w:t>新加</w:t></w:r></w:ins></w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>甲</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>乙</w:t></w:r></w:p></w:tc></w:tr></w:tbl><w:p><mc:AlternateContent><mc:Choice><w:r><w:t>一次</w:t></w:r></mc:Choice><mc:Fallback><w:r><w:t>一次</w:t></w:r></mc:Fallback></mc:AlternateContent></w:p></w:body></w:document>'}))
assert d.endswith("留新加\n甲 | 乙\n一次"), d; print("PASS docx and pptx keep order and layout")

raises(lambda: c.to_text("壞.docx", b"PK\x03\x04xx"), "讀不出內容"); raises(lambda: c.to_text("鎖.xlsx", b"\xd0\xcf\x11\xe0" + bytes(99)), "密碼"); raises(lambda: c.to_text("空.pptx", pack({"a": "b"})), "讀不出內容")
big, c.MAX_PART = c.MAX_PART, 100; raises(lambda: c.to_text("炸.docx", read("a.docx")), "太大"); c.MAX_PART = big
raises(lambda: c.to_text("e.docx", pack({"word/document.xml": '<!DOCTYPE a [<!ENTITY b "c">]><a>&b;</a>'})), "不正常")
assert c.to_text("a.json", b'{"a": 1}') is None and c.to_text("a.json", b"[" * 9999) is None and c.to_text("a.txt", b"x") is None and c.to_text("a.ipynb", b"[]") is None
nb = c.to_text("n.ipynb", json.dumps({"cells": [{"cell_type": "code", "source": ["a = 1\n", "a"], "outputs": [{"data": {"text/plain": ["1"], "image/png": "A" * 9000}}, {"text": "印出"}, {"ename": "E", "evalue": "錯"}]}, 5]}).encode())
assert "a = 1\na" in nb and "# 輸出：\n1" in nb and "印出" in nb and "E 錯" in nb and "1 張" in nb and len(nb) < 200, nb
assert c.slim("前 ![](data:image/png;base64," + "QUJD" * 99 + ") 後") == "前 ![](（內嵌圖片，已略過）) 後"; print("PASS bad files refused, embedded pictures dropped")

# 以前的討論 → 附加檔
rec = {"id": "0123456789ab", "topic": "稅率是多少？\n<b>", "created": 1700000000, "participants": [{"ai": "gpt"}], "status": "consensus", "stage": "done", "questions": [{"q": "哪一年"}], "answers": ["2023"],
       "final": {"text": "稅率是百分之五。" + "字" * 3000, "unresolved": "還沒查附加稅", "unsure": [{"text": "去年調降過"}]}, "messages": [{"kind": "debate", "body": "很長" * 9000}, {"kind": "feedback", "body": "改成只看營業稅"}]}
storage.save_debate("u", rec); storage.save_debate("u", {**rec, "id": "aaaaaaaaaaaa", "final": None})
got = e.load_attachments([{"debate": "0123456789ab"}, {"debate": "aaaaaaaaaaaa", "name": "沒做完"}, {"debate": "bbbbbbbbbbbb"}, {"debate": "../../config"}], "u"); f = got[0]
assert f["name"] == "以前的討論：稅率是多少？ b.md" and all(w in f["content"] for w in ("稅率是百分之五", "哪一年：2023", "還沒查附加稅", "去年調降過", "改成只看營業稅", "可能過期")) and "很長" not in f["content"] and len(f["content"]) < 3500, f
assert ["skipped" in x for x in got] == [False, True, True, True] and "還沒有結論" in got[1]["skipped"]
p = os.path.join(T, "AI討論_稅.json"); open(p, "w", encoding="utf-8").write(json.dumps(e.portable(rec), ensure_ascii=False)); g = e.load_attachments([{"path": p}])[0]
assert g["name"].startswith(c.OLD) and "很長" not in g["content"] and e.reread_attachments([g]) == []
assert e.load_attachments([{"name": "x.json", "content": json.dumps(rec)}])[0]["name"] == "以前的討論：x.md"
claim = lambda q: gate.check([{"text": "稅率", "source": f["name"], "quote": q}], "", None, lambda n: f["content"].splitlines() if n == f["name"] else [])[0]
assert claim("稅率是百分之五。")["ok"] and claim("稅率是百分之五。")["why"] and not claim("稅率是百分之九。")["ok"]; print("PASS past discussion: key points only, never counts as verified")

q = os.path.join(T, "a.docx"); a = e.load_attachments([{"path": q}, {"path": os.path.join(T, "p.png")}, {"path": os.path.join(T, "沒有.docx")}])
assert a[0]["turned"] and a[0]["content"] == w and "PDF" in a[1]["skipped"] and a[2]["skipped"] == e.GONE and e.reread_attachments(a) == []
F = tempfile.mkdtemp(); open(os.path.join(F, "n.md"), "w", encoding="utf-8").write("圖 data:image/png;base64," + "QUJD" * 99); m = e.load_attachments([{"path": os.path.join(F, "n.md")}])
print("PASS attachments")

for n, raw in (("a.json", b'{"topic":"t","messages":[],"participants":[],"questions":5,"answers":5,"final":{"text":"x"}}'), ("a.json", b'{"topic":"t","messages":[],"participants":[],"final":{"text":"x","unsure":5}}'), ("a.ipynb", b'{"cells":[{"outputs":5}]}')):
    assert e.load_attachments([{"name": n, "content": raw.decode()}])[0]["content"]   # 格式怪怪的檔案：當一般文字檔，不能當掉
print("PASS odd files")
