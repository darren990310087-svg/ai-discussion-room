import sys,os,time
sys.path.insert(0,os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")); import providers, loginwin
from unittest import mock
real_show=loginwin.show; shown=[]; loginwin.show=lambda u,own=True,before=(): shown.append((u,own))   # 測試時不要真的開網頁
L=os.path.join(os.path.dirname(os.path.abspath(__file__)),"lg"); bad=0
def check(n,c):
    global bad; bad+=not c; print("ok  " if c else "FAIL",n)
def run(cfg):
    providers.login_start("gpt","login",cfg)
    for _ in range(400):
        j=providers.login_poll("gpt")
        if j["done"]: return j
        time.sleep(.1)
P=lambda f:{"gpt_cli_path":os.path.join(L,f)}
j=run(P("fail.cmd")); check("cancelled login not shown as done", j["rc"]==1 and "沒有完成" in j["lines"][-1])
check("login url still found", any(u.startswith("https://auth.openai.com/") for u in j["urls"]))
old=lambda: (providers._slow_cache.update(gpt=(time.time(),"Free")), providers._left_cache.update(gpt=(time.time(),5)), providers._info_cache.update({("gpt","cli"):(time.time(),{"old":1})}))   # 上一個帳號的方案和額度
clean=lambda: not any("gpt" in c for c in (providers._slow_cache,providers._left_cache)) and ("gpt","cli") not in providers._info_cache
old(); j=run(P("ok.cmd")); time.sleep(.2); check("good login reported as done", j["rc"]==0 and "完成！" in j["lines"][-1]); check("new login asks plan and quota again", clean())
old()
with mock.patch.object(providers,"open_console",lambda c: None): providers.open_login("gpt","login",P("ok.cmd"))
check("terminal login asks again too", clean())
with mock.patch.object(providers,"_login_cmd",lambda a,m,c: providers._ASSUME_FAIL+"& 'C:\\nope\\codex.exe' login;"+providers._DONE):
    check("missing program not shown as done", run({})["rc"]==1)
R=lambda out,rc=0: mock.patch.object(providers,"_run",lambda *a,**k: mock.Mock(returncode=rc,stdout="",stderr=out))
for out,rc,want in (("Logged in using ChatGPT",0,True),("API key configured - sk-***\nAuthentication is checked when you send a request.",0,False),("Not logged in",1,False)):
    with R(out,rc): check(out, providers._run_login_check("gpt","x") is want)

providers.login_start("gpt","device",P("wait.cmd"))
for _ in range(400):
    j=providers.login_poll("gpt")
    if j["code"]: break
    time.sleep(.1)
check("device code shown", j["code"]=="ABCD-12EFG" and j["urls"]==["https://auth.openai.com/codex/device"] and not j["done"])
check("login page popped up once each", ("https://auth.openai.com/oauth/authorize?x=1",True) in shown and shown[-1]==("https://auth.openai.com/codex/device",False))
for u,w in (("https://accounts.google.com/o/oauth2/auth?x=1",True),("https://claude.ai/oauth/authorize?c=1",True),("https://chatgpt.com/codex/install.ps1",False),("https://evil.com/login?u=openai.com/login",False),("https://openai.com.evil.com/login",False),("http://localhost:1455",False)): check("url "+u[:40], loginwin.is_login_url(u) is w)
def front(before,after):   # 平常開著的 ChatGPT 分頁不能當成登入頁；沒有新視窗就由 App 打開
    got=[]
    with mock.patch.object(loginwin,"login_windows",lambda: after), mock.patch.object(loginwin,"bring_front",got.append), mock.patch.object(loginwin,"_allow_front",lambda: 0), mock.patch.object(os,"startfile",got.append): real_show("URL",True,before,1)
    return got
check("old ChatGPT tab is not the login page", front([(1,"ChatGPT")],[(1,"ChatGPT"),(2,"Log in - OpenAI")])==[2] and front([(1,"ChatGPT")],[(1,"Log in - OpenAI")])==[1] and front([(1,"ChatGPT")],[(1,"ChatGPT")])==["URL"])
check("window list works", isinstance(loginwin.login_windows(),list))
providers.kill_all(); time.sleep(1); check("waiting device login ends with the app", providers._jobs["gpt"]["proc"].poll() is not None)
# 全新電腦：沒有 winget / winget 失敗 → 官方安裝程式；winget 成功 → 不碰官方安裝程式
import subprocess,tempfile,shutil,websearch
def fresh(name, winget, want):
    d=tempfile.mkdtemp(prefix="fresh_"); W="$env:LOCALAPPDATA+'\\Microsoft\\WinGet\\Packages\\OpenAI.Codex_x'"; O="$env:LOCALAPPDATA+'\\Programs\\OpenAI\\Codex\\bin'"
    put=lambda b,n: "$null=New-Item -ItemType Directory -Force (%s);Copy-Item $env:windir\\System32\\whoami.exe (%s+'\\%s')" % (b,b,n)
    pre={"none":"","fail":"function winget{Write-Host FAKE-WINGET-FAIL};","ok":"function winget{Write-Host FAKE-WINGET;"+put(W,"codex-x86_64-pc-windows-msvc.exe")+"};"}[winget]
    pre+="function FakeGet($u){\"Write-Host OFFICIAL:$u;"+put(O,"codex.exe").replace("$","`$")+"\"};"
    env=dict(os.environ,LOCALAPPDATA=d,PATH=os.path.join(os.environ["windir"],"System32")+";"+os.path.join(os.environ["windir"],"System32","WindowsPowerShell","v1.0"))
    cmd=providers._login_cmd("gpt","install",{}).replace("irm https://","FakeGet https://"); assert "irm " not in cmd; env["CODEX_HOME"]=d
    cmd=cmd.replace("$env:Path=[Environment]::GetEnvironmentVariable('Path','User')+';'+","$env:Path=")
    r=subprocess.run(["powershell","-NoProfile","-ExecutionPolicy","Bypass","-Command","[Console]::OutputEncoding=[Text.Encoding]::UTF8;"+pre+cmd+";Write-Host ('PICK:'+$c)"],capture_output=True,text=True,encoding="utf-8",errors="replace",env=env,timeout=60,stdin=subprocess.DEVNULL)
    out=r.stdout+r.stderr; got=("OFFICIAL:https://chatgpt.com/codex/install.ps1" in out, out.split("PICK:")[-1].strip().endswith(want))
    check(name, got==(winget!="ok",True)); 
    if got!=(winget!="ok",True): print(out[-900:])
    with mock.patch.dict(os.environ,{"LOCALAPPDATA":d}), mock.patch.object(providers,"_which_fresh",lambda n:""): check("  app finds it", providers.find_codex("").startswith(d))
    shutil.rmtree(d,ignore_errors=True)
fresh("no winget -> official installer","none",r"Codex\bin\codex.exe"); fresh("winget broken -> official installer","fail",r"Codex\bin\codex.exe"); fresh("winget works -> no second installer","ok","windows-msvc.exe")
h=tempfile.mkdtemp(); e=os.path.join(h,".local","share","ego","active_version_dir"); os.makedirs(e); open(os.path.join(e,"ego-browser.exe"),"w").close()
with mock.patch.object(websearch.shutil,"which",lambda n:None), mock.patch.dict(os.environ,{"ProgramW6432":h,"ProgramFiles":h,"ProgramFiles(x86)":h,"LOCALAPPDATA":h,"USERPROFILE":h}): check("ego found in user folder", websearch.available())
with mock.patch.object(websearch.shutil,"which",lambda n:None), mock.patch.dict(os.environ,{"ProgramW6432":e,"ProgramFiles":e,"ProgramFiles(x86)":e,"LOCALAPPDATA":e,"USERPROFILE":e}): check("no ego", not websearch.available())
shutil.rmtree(h,ignore_errors=True)
# 登出：真的登出才算成功；全部用假的官方工具，絕對不能碰到真的帳號
import engine, main
def out(agent, rc=0, still=False, boom=None):
    on=[True]; calls=[]
    def fake(args,timeout=30):
        calls.append(args[1:])
        if args[-1]=="logout":
            if boom: raise boom
            on[0]=still; return mock.Mock(returncode=rc,stdout="",stderr="不行" if rc else "")
        return mock.Mock(returncode=0 if on[0] else 1,stdout='{"loggedIn": %s}' % str(on[0]).lower(),stderr="" if on[0] else "Not logged in")
    def rpc(exe,*m):
        calls.append(m); on[0]=still; return [{"_error":"不行"} if rc else True]
    providers._info_cache[(agent,"cli")]=(time.time(),{"old":1}); providers._login_cache[agent]=(time.time(),True,"FAKE"); providers.low_left[agent]=1
    with mock.patch.object(providers,"_run",fake), mock.patch.object(providers,"find_cli",lambda *a:"FAKE"), mock.patch.object(providers,"_grok_login",lambda: on[0]), mock.patch.object(providers,"_mistral_login",lambda: on[0]), mock.patch.object(providers,"_copilot_login",lambda: on[0]), mock.patch.object(providers,"_copilot_rpc",rpc):
        try: main.sign_out(agent); err=""
        except (providers.ProviderError,ValueError) as e: err=str(e)
        return err, calls, providers.logged_in(agent,{})
for a,want in (("claude",("auth","logout")),("gpt",("logout",)),("gemini",("logout",)),("grok",("logout",)),("mistral",("logout",)),("copilot",("account.logoutCurrent",))):
    err,calls,on=out(a); check("logout "+a, not err and tuple(calls[0])==want and not on and (a,"cli") not in providers._info_cache and a not in providers.low_left)
check("copilot logout failure is an error", "不行" in out("copilot",rc=1)[0] and "沒有登出成功" in out("copilot",still=True)[0])
with tempfile.TemporaryDirectory() as h2, mock.patch.dict(os.environ,{"VIBE_HOME":h2,"COPILOT_HOME":h2,"GH_TOKEN":"","GITHUB_TOKEN":"","COPILOT_GITHUB_TOKEN":""}):
    a=(providers._mistral_login(),providers._copilot_login()); open(os.path.join(h2,"auth_mechanism.json"),"w").write("{}")
    put=lambda s: open(os.path.join(h2,"config.json"),"w").write("// c\n"+s); put('{"loggedInUsers": [], "lastLoggedInUser": {"login":"x"}}'); b=providers._copilot_login(); put('{"loggedInUsers": [\n {"login":"x"}]}')
    check("login files", a==(False,False) and not b and providers._mistral_login() and providers._copilot_login())
for m in ("login","install"):
    with mock.patch.object(providers,"find_cli",lambda *a: r"C:\it's\vibe.exe"): c=providers._login_cmd("mistral",m,{})
    check("mistral skips the setup wizard "+m, "--setup" not in c and "vibe-acp.exe" in c and (m=="install" or "it''s" in c))
# 用假的 Vibe 真的跑一次登入流程：拿到網址 → 開瀏覽器（換成印字）→ 等完成；失敗要回報失敗
FAKE=r"""import sys,json
K="browser-auth-delegated"
for l in sys.stdin:
    q=json.loads(l); m=q["params"].get("_meta") or {}
    if q["method"]=="initialize": r={"ok":(q["params"]["clientCapabilities"]["_meta"][K])}
    elif m["action"]=="start": r={"_meta":{K:{"attemptId":"a1","signInUrl":"@URL@"}}}
    else: r={"_meta":{K:{"status":"completed" if m["attemptId"]=="a1" and @OK@ else "x"}}}
    print("log line" if 0 else json.dumps({"jsonrpc":"2.0","method":"note","params":{}}),flush=True); print(json.dumps({"jsonrpc":"2.0","id":q["id"],"result":r}),flush=True)
"""
def vibe(url,ok):
    with tempfile.TemporaryDirectory() as d:
        f=os.path.join(d,"v.py"); open(f,"w").write(FAKE.replace("@URL@",url).replace("@OK@",str(ok)))
        c=providers._mistral_setup(sys.executable).replace("$s.UseShellExecute","$s.Arguments='\"%s\"';$s.UseShellExecute" % f).replace("Start-Process $a.signInUrl","Write-Host OPENED")
        r=subprocess.run(["powershell","-NoProfile","-Command",providers._ASSUME_FAIL+c+";exit $LASTEXITCODE"],capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=60,stdin=subprocess.DEVNULL)
        return r.returncode, "OPENED" in r.stdout, url in r.stdout
from concurrent.futures import ThreadPoolExecutor
U="https://auth.mistral.ai/login?a=1"
with ThreadPoolExecutor(3) as ex: got=list(ex.map(lambda x: vibe(*x),((U,True),(U,False),("C:/evil.exe",True))))
check("mistral login flow", got==[(0,True,True),(1,True,True),(1,False,False)] or print(got))
check("still logged in is an error", "沒有登出成功" in out("gpt",still=True)[0]); check("failed command is an error", "不行" in out("gemini",rc=1)[0] and out("claude",boom=subprocess.TimeoutExpired("x",1))[0])
engine._running["x"]=mock.Mock(ais=lambda: ["gpt"]); err,calls,_=out("gpt"); check("no logout while in use", "正在討論" in err and not calls and not out("claude")[0]); engine._running.clear()
sys.exit(bad)
