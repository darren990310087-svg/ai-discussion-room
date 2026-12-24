//! App 的視窗，由 main.py 啟動。
//! aidiscuss-window.exe <網址> <資料夾>：主畫面，用 Windows 內建的 WebView2 顯示本機的網頁。
//! aidiscuss-window.exe --pick folder|files|import：選資料夾或檔案，選到的位置一行一個印出來；取消就什麼都不印。
#![windows_subsystem = "windows"]
use std::{env, process::{Command, exit}};
use tao::{
    dpi::LogicalSize,
    event::{Event, WindowEvent},
    event_loop::{ControlFlow, EventLoop},
    platform::windows::{IconExtWindows, WindowBuilderExtWindows},
    window::{Icon, WindowBuilder},
};
use windows::{
    Win32::{
        System::Com::{CLSCTX_INPROC_SERVER, COINIT_APARTMENTTHREADED, CoCreateInstance, CoInitializeEx},
        UI::{
            HiDpi::{DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2, SetProcessDpiAwarenessContext},
            Shell::{Common::COMDLG_FILTERSPEC, FOS_ALLOWMULTISELECT, FOS_FILEMUSTEXIST, FOS_FORCEFILESYSTEM, FOS_PATHMUSTEXIST, FOS_PICKFOLDERS, FileOpenDialog, IFileOpenDialog, SIGDN_FILESYSPATH},
            WindowsAndMessaging::GetForegroundWindow,
        },
    },
    core::w,
};
use wry::{NewWindowResponse, WebContext, WebViewBuilder, WebViewBuilderExtWindows};

const BG: (u8, u8, u8, u8) = (0x1C, 0x18, 0x34, 255); // 畫面還沒出來時的底色，才不會先閃一下白色
const NO_WEBVIEW: i32 = 3; // main.py 看到這個代碼，會改用 Chrome 或 Edge 開視窗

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
    events.run(move |event, _, flow| {
        *flow = ControlFlow::Wait;
        if let Event::WindowEvent { event: WindowEvent::CloseRequested, .. } = event {
            *flow = ControlFlow::Exit;
        }
    });
}
