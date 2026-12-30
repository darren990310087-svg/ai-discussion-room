//! App 的視窗，由 main.py 啟動。
//! aidiscuss-window.exe <網址> <資料夾>：主畫面，用 Windows 內建的 WebView2 顯示本機的網頁。
//! 　main.py 從標準輸入告訴它：busy 有工作在做、idle 沒有、show 把視窗叫出來、bye 要關掉它了。
//! 　App 開著時右下角一直有圖示；按 X 只是把視窗藏起來，在圖示按右鍵選「結束」才會真的結束。
//! aidiscuss-window.exe --pick folder|files|import：選資料夾或檔案，選到的位置一行一個印出來；取消就什麼都不印。
#![windows_subsystem = "windows"]
use std::{env, io::BufRead, process::{Command, exit}, sync::atomic::{AtomicBool, Ordering::SeqCst}, thread};
use tao::{
    dpi::LogicalSize,
    event::{Event, WindowEvent},
    event_loop::{ControlFlow, EventLoop},
    platform::windows::{IconExtWindows, WindowBuilderExtWindows, WindowExtWindows},
    window::{Icon, WindowBuilder},
};
use windows::{
    Win32::{
        Foundation::{HWND, LPARAM, LRESULT, POINT, WPARAM},
        System::Com::{CLSCTX_INPROC_SERVER, COINIT_APARTMENTTHREADED, CoCreateInstance, CoInitializeEx},
        System::LibraryLoader::GetModuleHandleW,
        UI::{
            HiDpi::{DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2, SetProcessDpiAwarenessContext},
            Shell::{Common::COMDLG_FILTERSPEC, FOS_ALLOWMULTISELECT, FOS_FILEMUSTEXIST, FOS_FORCEFILESYSTEM, FOS_PATHMUSTEXIST, FOS_PICKFOLDERS, FileOpenDialog, IFileOpenDialog, SIGDN_FILESYSPATH},
            Shell::{DefSubclassProc, NIF_ICON, NIF_INFO, NIF_MESSAGE, NIF_TIP, NIM_ADD, NIM_DELETE, NIM_MODIFY, NIN_BALLOONUSERCLICK, NOTIFYICONDATAW, SetWindowSubclass, Shell_NotifyIconW},
            WindowsAndMessaging::{
                AppendMenuW, CreatePopupMenu, DestroyMenu, GetCursorPos, GetForegroundWindow, GetSystemMetrics, HICON, IMAGE_ICON, IsIconic, LR_SHARED, LoadImageW, MF_STRING, PostMessageW, RegisterWindowMessageW,
                SM_CXSMICON, SW_HIDE, SW_RESTORE, SW_SHOW, SetForegroundWindow, ShowWindow, TPM_NONOTIFY, TPM_RETURNCMD, TrackPopupMenu, WM_APP, WM_CLOSE, WM_LBUTTONUP, WM_RBUTTONUP,
            },
        },
    },
    core::{PCWSTR, w},
};
use wry::{NewWindowResponse, WebContext, WebViewBuilder, WebViewBuilderExtWindows};

const BG: (u8, u8, u8, u8) = (0x1C, 0x18, 0x34, 255); // 畫面還沒出來時的底色，才不會先閃一下白色
const NO_WEBVIEW: i32 = 3; // main.py 看到這個代碼，會改用 Chrome 或 Edge 開視窗

const QUIT: i32 = 4; // 使用者在右下角選「結束」：main.py 看到就停止工作、馬上結束
const TRAY: u32 = WM_APP + 71; // 右下角圖示被點了
const WORD: u32 = WM_APP + 72; // main.py 說了一句話：0 idle、1 busy、2 show、3 main.py 不在了、4 bye
static BUSY: AtomicBool = AtomicBool::new(false);
static HIDDEN: AtomicBool = AtomicBool::new(false);
static TOLD: AtomicBool = AtomicBool::new(false); // 「藏到右下角」的通知，每次開 App 只說一次

/// 更新右下角的圖示，還沒有就放一個。tell：順便跳出的通知。
fn tray(hwnd: HWND, tell: &str) {
    fn put(to: &mut [u16], text: &str) {
        for (a, b) in to.iter_mut().zip(text.encode_utf16()) {
            *a = b;
        }
    }
    let mut n = NOTIFYICONDATAW { cbSize: size_of::<NOTIFYICONDATAW>() as u32, hWnd: hwnd, uID: 1, uFlags: NIF_ICON | NIF_MESSAGE | NIF_TIP, uCallbackMessage: TRAY, ..Default::default() };
    put(&mut n.szTip, if BUSY.load(SeqCst) { "AI協作討論室：工作中" } else { "AI協作討論室：目前沒有工作" });
    if !tell.is_empty() {
        n.uFlags |= NIF_INFO;
        put(&mut n.szInfoTitle, "AI協作討論室");
        put(&mut n.szInfo, tell);
    }
    unsafe {
        let size = GetSystemMetrics(SM_CXSMICON);
        if let Ok(i) = GetModuleHandleW(None).and_then(|m| LoadImageW(Some(m.into()), PCWSTR(1 as _), IMAGE_ICON, size, size, LR_SHARED)) {
            n.hIcon = HICON(i.0);
        }
        if !Shell_NotifyIconW(NIM_MODIFY, &n).as_bool() {
            let _ = Shell_NotifyIconW(NIM_ADD, &n);
        }
    }
}

/// 拿掉圖示。視窗程式結束前沒有拿，圖示會留到滑鼠移過去才消失。
fn untray(hwnd: HWND) {
    let n = NOTIFYICONDATAW { cbSize: size_of::<NOTIFYICONDATAW>() as u32, hWnd: hwnd, uID: 1, ..Default::default() };
    let _ = unsafe { Shell_NotifyIconW(NIM_DELETE, &n) };
}

fn open(hwnd: HWND) {
    HIDDEN.store(false, SeqCst);
    unsafe {
        let _ = ShowWindow(hwnd, if IsIconic(hwnd).as_bool() { SW_RESTORE } else { SW_SHOW });
        let _ = SetForegroundWindow(hwnd);
    }
}

/// 右鍵選單 → 1 打開、2 結束、0 沒有選。
fn menu(hwnd: HWND) -> i32 {
    unsafe {
        let Ok(m) = CreatePopupMenu() else { return 0 };
        let _ = AppendMenuW(m, MF_STRING, 1, w!("打開"));
        let _ = AppendMenuW(m, MF_STRING, 2, if BUSY.load(SeqCst) { w!("結束（會停止正在做的工作）") } else { w!("結束") });
        let mut at = POINT::default();
        let _ = GetCursorPos(&mut at);
        let _ = SetForegroundWindow(hwnd); // 沒有這行，點選單外面不會收起來
        let got = TrackPopupMenu(m, TPM_RETURNCMD | TPM_NONOTIFY, at.x, at.y, None, hwnd, None).0;
        let _ = DestroyMenu(m);
        got
    }
}

/// 視窗收到的訊息先經過這裡。again：檔案總管重開時的通知，圖示要重新放一次。
unsafe extern "system" fn watch(hwnd: HWND, msg: u32, a: WPARAM, b: LPARAM, _: usize, again: usize) -> LRESULT {
    match msg {
        WM_CLOSE => {
            if !HIDDEN.swap(true, SeqCst) {
                let _ = unsafe { ShowWindow(hwnd, SW_HIDE) };
                tray(hwnd, if TOLD.swap(true, SeqCst) { "" } else { "App 還在背景執行。點這個圖示可以打開，按右鍵可以結束。" });
            }
            return LRESULT(0);
        }
        TRAY => {
            let what = b.0 as u32;
            let go = if what == WM_LBUTTONUP || what == NIN_BALLOONUSERCLICK { 1 } else if what == WM_RBUTTONUP { menu(hwnd) } else { 0 };
            if go == 1 {
                open(hwnd);
            } else if go == 2 {
                untray(hwnd);
                exit(QUIT);
            }
            return LRESULT(0);
        }
        WORD => {
            match a.0 {
                2 => open(hwnd),
                3 if HIDDEN.load(SeqCst) => {
                    untray(hwnd);
                    exit(0);
                }
                4 => untray(hwnd),
                n @ 0..=1 => {
                    if BUSY.swap(n == 1, SeqCst) != (n == 1) {
                        tray(hwnd, "");
                    }
                }
                _ => {}
            }
            return LRESULT(0);
        }
        _ if msg as usize == again => tray(hwnd, ""),
        _ => {}
    }
    unsafe { DefSubclassProc(hwnd, msg, a, b) }
}

fn pick(kind: &str) -> windows::core::Result<()> {
    unsafe {
        let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2); // 不然高解析度螢幕上字會糊
        CoInitializeEx(None, COINIT_APARTMENTTHREADED).ok()?;
        let dialog: IFileOpenDialog = CoCreateInstance(&FileOpenDialog, None, CLSCTX_INPROC_SERVER)?;
        let more = if kind == "folder" { FOS_PICKFOLDERS } else { FOS_ALLOWMULTISELECT | FOS_FILEMUSTEXIST };
        dialog.SetOptions(dialog.GetOptions()? | FOS_FORCEFILESYSTEM | FOS_PATHMUSTEXIST | more)?;
        if kind == "folder" {
            dialog.SetTitle(w!("選擇專案資料夾"))?;
            dialog.SetOkButtonLabel(w!("選擇這個資料夾"))?;
        } else {
            dialog.SetTitle(if kind == "import" { w!("選擇要匯入的討論檔（可多選）") } else { w!("選擇要附加的檔案（可多選）") })?;
            dialog.SetFileTypes(&[
                COMDLG_FILTERSPEC { pszName: w!("文件與程式碼"), pszSpec: w!("*.txt;*.md;*.docx;*.xlsx;*.pptx;*.ipynb;*.py;*.js;*.ts;*.tsx;*.jsx;*.json;*.html;*.css;*.java;*.cs;*.go;*.rs;*.c;*.cpp;*.h;*.yml;*.yaml;*.toml;*.ini;*.sql;*.sh;*.ps1;*.xml;*.csv;*.log;*.vue;*.php;*.rb;*.kt;*.swift") },
                COMDLG_FILTERSPEC { pszName: w!("所有檔案"), pszSpec: w!("*.*") },
            ])?;
        }
        // 使用者剛在 App 裡按下按鈕，最前面的就是 App 視窗：當成擁有者，選擇視窗才不會被壓在後面
        if dialog.Show(Some(GetForegroundWindow())).is_err() {
            return Ok(()); // 按了取消
        }
        let items = dialog.GetResults()?;
        for i in 0..items.GetCount()? {
            println!("{}", items.GetItemAt(i)?.GetDisplayName(SIGDN_FILESYSPATH)?.to_string()?);
        }
    }
    Ok(())
}

fn main() {
    let args: Vec<String> = env::args().skip(1).collect();
    if let [flag, kind] = args.as_slice() {
        if flag == "--pick" {
            exit(if pick(kind).is_ok() { 0 } else { 1 });
        }
    }
    let [url, data] = args.as_slice() else {
        // 直接點這個檔案（例如從工作列的釘選打開）：改開主程式
        if let Ok(me) = env::current_exe() {
            if let Some(main) = me.parent().and_then(|d| d.parent()).map(|d| d.join("ClaudeMuseArena.exe")).filter(|p| p.is_file()) {
                let _ = Command::new(main).spawn();
            }
        }
        return;
    };
    let home = url.split('#').next().unwrap_or_default().to_string();
    if !home.starts_with("http://127.0.0.1:") || !home.ends_with('/') {
        exit(1);
    }
    if wry::webview_version().is_err() {
        exit(NO_WEBVIEW);
    }
    let events = EventLoop::new();
    let icon = Icon::from_resource(1, None).ok();
    let window = WindowBuilder::new()
        .with_title("AI協作討論室")
        .with_inner_size(LogicalSize::new(1280.0, 860.0))
        .with_maximized(true)
        .with_background_color(BG)
        .with_window_icon(icon.clone())
        .with_taskbar_icon(icon)
        .build(&events)
        .unwrap_or_else(|_| exit(NO_WEBVIEW));
    let mut context = WebContext::new(Some(data.into()));
    let _view = WebViewBuilder::new_with_web_context(&mut context)
        .with_url(url)
        .with_background_color(BG)
        .with_devtools(false)
        .with_navigation_handler(move |to| to.starts_with(&home)) // 這個視窗只能顯示 App 自己的畫面
        .with_new_window_req_handler(|_, _| NewWindowResponse::Deny) // 外面的網頁由 main.py 用預設瀏覽器打開
        // 視窗縮小時不要放慢計時器，不然心跳停掉，背景程式會以為視窗關了
        // 不用顯示卡：畫面很簡單，實測一樣順，記憶體從 309 MB 降到 131 MB，開得也比較快
        .with_additional_browser_args("--disable-gpu --disable-features=msWebOOUI,msPdfOOUI --disable-background-timer-throttling --disable-renderer-backgrounding --disable-backgrounding-occluded-windows")
        .build(&window)
        .unwrap_or_else(|_| exit(NO_WEBVIEW));
    let id = window.hwnd() as isize;
    unsafe {
        let _ = SetWindowSubclass(HWND(id as _), Some(watch), 1, RegisterWindowMessageW(w!("TaskbarCreated")) as usize);
    }
    tray(HWND(id as _), "");
    thread::spawn(move || {
        let say = |n: usize| unsafe {
            let _ = PostMessageW(Some(HWND(id as _)), WORD, WPARAM(n), LPARAM(0));
        };
        for line in std::io::stdin().lock().lines().map_while(Result::ok) {
            match line.trim() {
                "idle" => say(0),
                "busy" => say(1),
                "show" => say(2),
                "bye" => say(4),
                _ => {}
            }
        }
        say(3);
    });
    events.run(move |event, _, flow| {
        *flow = ControlFlow::Wait;
        if let Event::WindowEvent { event: WindowEvent::CloseRequested, .. } = event {
            *flow = ControlFlow::Exit;
        }
    });
}
