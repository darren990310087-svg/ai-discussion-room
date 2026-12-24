# 編譯 App 的視窗（Rust）→ app\aidiscuss-window.exe。改過 window\ 裡的程式才需要跑。
# 需要 Rust（https://rustup.rs）和 Visual Studio 的 C++ 工具。
$ErrorActionPreference = 'Stop'
$cargo = (Get-Command cargo -ErrorAction SilentlyContinue).Source ?? "$env:USERPROFILE\.cargo\bin\cargo.exe"
$env:CARGO_TARGET_DIR = "$PSScriptRoot\..\build\window"
$env:RUSTFLAGS = "--remap-path-prefix=$env:USERPROFILE=~ -Ctarget-feature=+crt-static"   # 不要把這台電腦的使用者名稱編進去；也不需要另外裝 VC++ 執行元件
& $cargo build --release --locked --manifest-path "$PSScriptRoot\Cargo.toml"
if ($LASTEXITCODE) { throw "編譯失敗" }
Copy-Item "$env:CARGO_TARGET_DIR\release\aidiscuss-window.exe" "$PSScriptRoot\..\app\aidiscuss-window.exe" -Force
Get-Item "$PSScriptRoot\..\app\aidiscuss-window.exe" | Select-Object Name, Length
