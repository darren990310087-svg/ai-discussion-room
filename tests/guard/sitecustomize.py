# 每個測試啟動時 Python 會自動載入這個檔（run.ps1 設定 PYTHONPATH）：測試不准啟動真的 AI 程式，才不會用到使用者的額度
import os, re, sys


def _guard(event, args):
    if event == "subprocess.Popen":
        cmd = args[1] if isinstance(args[1], str) else (list(args[1]) or [""])[0]
        m = re.match(r'\s*(?:"([^"]*)"|(\S+))', str(cmd)) if isinstance(args[1], str) else None
        first = (m.group(1) or m.group(2)) if m else str(cmd)   # 只看要啟動的程式，不看後面的參數
        for x in (str(args[0] or ""), first):
            if re.split(r"[\\/]", x)[-1].lower().split(".")[0] in ("claude", "codex", "agy", "grok", "vibe", "vibe-acp", "copilot"):
                sys.stderr.write(f"FAIL 測試想啟動真的 AI 程式：{x}｜{str(args[1])[:160]}\n")
                raise RuntimeError("測試不准啟動真的 AI 程式")


sys.addaudithook(_guard)

# 沒有經過 run.ps1、直接執行某個測試時，也不能碰到使用者真正的設定和紀錄（那些測試第一行會載入這個檔）
if os.path.normcase(os.environ.get("APPDATA", "")) == os.path.normcase(os.path.expanduser(r"~\AppData\Roaming")):
    import atexit, shutil, tempfile
    os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cma_test_"); atexit.register(shutil.rmtree, os.environ["APPDATA"], True)
