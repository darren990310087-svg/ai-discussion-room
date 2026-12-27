import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import storage
storage.PREFS_PATH = os.path.join(os.environ["TEMP"], "prefs_tmp.json")
ok = True
def check(n, c, i=""):
    global ok
    ok &= bool(c); print(("PASS " if c else "FAIL ") + n, "" if c else i)
storage.reset_prefs()
check("empty when missing", storage.load_prefs() == {})
storage.save_prefs({"sel": {"claude": {"on": True, "role": "devil", "custom": "x" * 999, "pct": 500, "tok": "abc"},
                                "gpt": {"on": False, "role": "pragmatic"}, "evil": {"on": True}},
                        "auto": {"on": True, "pct": 7, "tok": 50000, "max": 99}, "web": False, "webEng": "ego",
                        "clarify": False, "rounds": 99, "qMode": "tokens", "junk": "<script>"}); p = storage.load_prefs()
check("unknown keys dropped", "junk" not in p and "evil" not in p["sel"])
check("ranges clamped", p["sel"]["claude"]["pct"] == 100 and "tok" not in p["sel"]["claude"] and p["rounds"] == 8 and p["auto"]["max"] == 20)
check("custom role capped", len(p["sel"]["claude"]["custom"]) == 200)
check("round-trips from disk", storage.load_prefs() == p)
check("rsi role kept", storage.clean_prefs({"rsi": {"claude": {"role": "security", "custom": "x" * 300, "model": "opus", "effort": "low", "bad": 1}}})["rsi"]["claude"] == {"role": "security", "custom": "x" * 200, "model": "opus", "effort": "low"})
check("rsi jump switch kept", storage.clean_prefs({"rsiJump": False})["rsiJump"] is False)
check("bad values rejected", storage.clean_prefs({"webEng": "x", "qMode": "y", "sel": "no"}) == {"sel": {}})
check("newer rev saves", storage.save_prefs({"rounds": 3}, 1000) and storage.load_prefs().get("rounds") == 3)
check("older rev ignored", storage.save_prefs({"rounds": 7}, 999) is False and storage.load_prefs().get("rounds") == 3)
check("next rev saves", storage.save_prefs({"rounds": 6}, 1001) and storage.load_prefs().get("rounds") == 6)
storage.reset_prefs()
check("reset removes file", not os.path.exists(storage.PREFS_PATH))
print("ALL OK" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
