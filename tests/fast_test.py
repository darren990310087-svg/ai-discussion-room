# 開 App 時不等登入檢查：還沒查完先回「檢查中」（None），查完自動變成已就緒
import os, sys, threading, time, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import storage, providers, main
gate = threading.Event()
providers.find_cli = lambda a, c: a + ".exe"
providers._run = lambda *a: (gate.wait(60), types.SimpleNamespace(returncode=0, stdout='{"loggedIn": true}', stderr=""))[1]
cfg, ask = storage.load_config(), ("claude", "gpt", "gemini")   # Grok 只看設定檔，沒有查詢程式
c = main.public_config(cfg, wait=False)["ready"]; assert [c[a] for a in ask] == [None] * 3, c
gate.set(); end = time.time() + 60
while time.time() < end and not all(c[a] for a in ask): time.sleep(.1); c = main.public_config(cfg, wait=False)["ready"]
assert [c[a] for a in ask] == [True] * 3, c
assert main.find_browser()[0] in ("chrome", "edge"); print("PASS")
