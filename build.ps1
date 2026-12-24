# Build: dist\ClaudeMuseArena\ClaudeMuseArena.exe
# 用資料夾版（onedir）：單一檔案版每次開啟都要先解壓 10 MB 到暫存資料夾，還會被防毒掃描，開得慢。
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
& "$PSScriptRoot\tools\save_version.ps1" -Message "從 App 重新打包 $(Get-Date -Format 'yyyy-MM-dd HH:mm')"
if (-not (Test-Path .venv)) { py -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -q --disable-pip-version-check pyinstaller
if ($LASTEXITCODE -ne 0) { Write-Host "打包失敗：安裝 PyInstaller 出錯" -ForegroundColor Red; exit 1 }
.\.venv\Scripts\python.exe tools\make_icon.py
if ($LASTEXITCODE -ne 0) { Write-Host "打包失敗：產生圖示出錯" -ForegroundColor Red; exit 1 }
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onedir --windowed `
  --name ClaudeMuseArena --icon app\icon.ico `
  --add-data "app\ui;ui" --add-data "app\ego_search.mjs;." --add-data "app\aidiscuss-window.exe;." --paths app app\main.py
# 打包失敗（例如程式還開著、檔案被鎖住）就停下，不要假裝成功
if ($LASTEXITCODE -ne 0 -or -not (Test-Path dist\ClaudeMuseArena\_internal)) { Write-Host "打包失敗：請先關掉 AI協作討論室再試一次" -ForegroundColor Red; exit 1 }
# 舊的單一檔案版已經不用了，刪掉避免開錯
if (Test-Path dist\ClaudeMuseArena.exe) { Remove-Item dist\ClaudeMuseArena.exe -Force }
# 在專案資料夾放一個捷徑，雙擊就能開
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut("$PSScriptRoot\AI協作討論室.lnk")
$lnk.TargetPath = "$PSScriptRoot\dist\ClaudeMuseArena\ClaudeMuseArena.exe"
$lnk.WorkingDirectory = "$PSScriptRoot\dist\ClaudeMuseArena"
$lnk.IconLocation = "$PSScriptRoot\dist\ClaudeMuseArena\ClaudeMuseArena.exe,0"
$lnk.Save()
Write-Host "Done: $PSScriptRoot\dist\ClaudeMuseArena\ClaudeMuseArena.exe"
