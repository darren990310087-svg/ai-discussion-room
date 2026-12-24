# 產生可以發送給別人的安裝檔：release\AI協作討論室-安裝程式-v<版本>.exe
# 步驟：打包程式 → 資安檢查（不能夾帶密碼、個人資料）→ 壓縮 + 雜湊 → 用 Windows 內建 IExpress 做成單一安裝檔
param([string]$Version = "1.01")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if ($Version -notmatch '^\d+(\.\d+){1,2}$') { throw "版本號格式要像 1.0 或 1.0.1" }

# 0) 全部測試（含額度用量測試）沒過就不打包
& "$PSScriptRoot\tests\run.ps1"
if ($LASTEXITCODE -ne 0) { Write-Host "測試沒通過，已停止打包" -ForegroundColor Red; exit 1 }
& "$PSScriptRoot\tools\save_version.ps1" -Message "v$Version"

# 1) 視窗（Rust）沒改過的話幾秒就好；再打包程式（放在獨立資料夾，不會影響正在執行的 dist 版本）
$out = Join-Path $PSScriptRoot "build\release"
if (Test-Path $out) { Remove-Item $out -Recurse -Force }
& "$PSScriptRoot\window\build.ps1"
$ErrorActionPreference = "Continue"   # PyInstaller 把一般訊息寫到 stderr，不能當成錯誤
if (-not (Test-Path .venv)) { py -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -q --disable-pip-version-check pyinstaller
if ($LASTEXITCODE -ne 0) { Write-Host "安裝 PyInstaller 失敗" -ForegroundColor Red; exit 1 }
.\.venv\Scripts\python.exe tools\make_icon.py | Out-Null
$R = $PSScriptRoot
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onedir --windowed --log-level WARN `
  --name ClaudeMuseArena --icon "$R\app\icon.ico" --add-data "$R\app\ui;ui" --add-data "$R\app\ego_search.mjs;." --add-data "$R\app\aidiscuss-window.exe;." --paths "$R\app" `
  --distpath "$out\dist" --workpath "$out\work" --specpath "$out" "$R\app\main.py" 2>&1 | Out-Null
$app = Join-Path $out "dist\ClaudeMuseArena"
if ($LASTEXITCODE -ne 0 -or -not (Test-Path "$app\_internal")) { Write-Host "打包失敗，停止產生安裝檔" -ForegroundColor Red; exit 1 }
$ErrorActionPreference = "Stop"

# 2) 資安檢查：安裝檔裡只能有程式本身
$bad = @()
$allowedExt = ".exe", ".dll", ".pyd", ".zip", ".html", ".css", ".js", ".mjs", ".svg", ".png", ".ico", ".txt", ".pyc", ".apk", ""
foreach ($f in Get-ChildItem $app -Recurse -File) {
    if ($f.Name -match '(?i)(config\.json|google_oauth|credentials|\.env$|\.pem$|\.key$|token|secret|debates|snapshots)') { $bad += "可疑檔名：$($f.FullName)" }
    if ($allowedExt -notcontains $f.Extension.ToLower() -and $f.Name -notmatch '^(LICENSE.*|METADATA|RECORD|WHEEL|INSTALLER|REQUESTED|top_level\.txt)$') {
        $bad += "非預期的檔案類型：$($f.FullName)"
    }
}
# 內容掃描：金鑰格式、Google 用戶端密碼、電子郵件、本機使用者資料夾路徑
$patterns = @('client_secret', 'GOCSPX-', 'refresh_token_enc"\s*:\s*"[A-Za-z0-9]', 'sk-[A-Za-z0-9_-]{20,}', 'AIza[0-9A-Za-z_-]{30,}',
              'BEGIN (RSA |EC )?PRIVATE KEY', '[A-Za-z0-9._%+-]+@(gmail|yahoo|hotmail|outlook)\.com',
              [regex]::Escape($env:USERPROFILE), [regex]::Escape($env:USERNAME + '\OneDrive'))
foreach ($f in Get-ChildItem $app -Recurse -File | Where-Object { $_.Length -lt 30MB }) {
    $text = [Text.Encoding]::GetEncoding(28591).GetString([IO.File]::ReadAllBytes($f.FullName))
    # Python 標準函式庫內建的原作者署名不算個人資料
    $text = $text.Replace("amauryfa@gmail.com", "").Replace("mike.verdone@gmail.com", "")
    foreach ($p in $patterns) { if ($text -match $p) { $bad += "內容符合「$p」：$($f.Name)" } }
}
if ($bad) { $bad | ForEach-Object { Write-Host $_ -ForegroundColor Red }; Write-Host "資安檢查沒通過，已停止" -ForegroundColor Red; exit 1 }
Write-Host "資安檢查通過：沒有密碼、金鑰、電子郵件或個人路徑" -ForegroundColor Green

# 3) 準備安裝內容
$stage = Join-Path $env:TEMP ("cma_pkg_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory $stage | Out-Null
try {
    $zip = Join-Path $stage "payload.zip"
    Compress-Archive -Path "$app\*" -DestinationPath $zip -CompressionLevel Optimal
    $hash = (Get-FileHash $zip -Algorithm SHA256).Hash
    $utf8Bom = New-Object Text.UTF8Encoding $true
    $inst = [IO.File]::ReadAllText("$PSScriptRoot\tools\installer\install.ps1").Replace("__VERSION__", $Version).Replace("__SHA256__", $hash)
    [IO.File]::WriteAllText("$stage\install.ps1", $inst, $utf8Bom)
    Copy-Item "$PSScriptRoot\tools\installer\uninstall.ps1" "$stage\uninstall.ps1"
    [IO.File]::WriteAllText("$stage\run.cmd", "@powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"%~dp0install.ps1`"`r`n", (New-Object Text.ASCIIEncoding))

    # 4) IExpress 單一安裝檔（Windows 內建工具，不需要另外下載）
    $rel = Join-Path $PSScriptRoot "release"
    New-Item -ItemType Directory -Force $rel | Out-Null
    $tmpExe = Join-Path $stage "AIArena.exe"
    $sed = @"
[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=1
HideExtractAnimation=1
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=%InstallPrompt%
DisplayLicense=%DisplayLicense%
FinishMessage=%FinishMessage%
TargetName=%TargetName%
FriendlyName=%FriendlyName%
AppLaunched=%AppLaunched%
PostInstallCmd=%PostInstallCmd%
AdminQuietInstCmd=%AdminQuietInstCmd%
UserQuietInstCmd=%UserQuietInstCmd%
SourceFiles=SourceFiles
[Strings]
InstallPrompt=
DisplayLicense=
FinishMessage=
TargetName=$tmpExe
FriendlyName=AI Arena
AppLaunched=cmd.exe /d /c run.cmd
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=
FILE0="payload.zip"
FILE1="install.ps1"
FILE2="uninstall.ps1"
FILE3="run.cmd"
[SourceFiles]
SourceFiles0=$stage\
[SourceFiles0]
%FILE0%=
%FILE1%=
%FILE2%=
%FILE3%=
"@
    [IO.File]::WriteAllText("$stage\pkg.sed", $sed, (New-Object Text.ASCIIEncoding))
    $p = Start-Process "$env:SystemRoot\System32\iexpress.exe" -ArgumentList "/N", "/Q", "$stage\pkg.sed" -Wait -PassThru -WindowStyle Hidden
    if (-not (Test-Path $tmpExe)) { throw "IExpress 沒有產生安裝檔（代碼 $($p.ExitCode)）" }

    $setup = Join-Path $rel "AI協作討論室-安裝程式-v$Version.exe"
    Copy-Item $tmpExe $setup -Force
    # 也附一份免安裝的壓縮檔（解壓後直接執行 ClaudeMuseArena.exe）
    $portable = Join-Path $rel "AI協作討論室-免安裝版-v$Version.zip"
    Copy-Item $zip $portable -Force

    # 5) 雜湊值：收到的人可以比對，確認檔案沒被改過
    $sums = foreach ($f in $setup, $portable) { "{0}  {1}" -f (Get-FileHash $f -Algorithm SHA256).Hash, (Split-Path $f -Leaf) }
    [IO.File]::WriteAllLines((Join-Path $rel "SHA256.txt"), [string[]]$sums, $utf8Bom)
    Copy-Item "$PSScriptRoot\tools\installer\README-給使用者.txt" (Join-Path $rel "使用說明.txt") -Force
    # 6) 新版做好之後，自動刪掉 release 裡的舊版安裝檔與免安裝版，只留最新的
    Get-ChildItem -LiteralPath $rel -File | Where-Object {
        $_.Name -match '^AI協作(?:討論室|競技場)-(安裝程式|免安裝版)-v(\d+(?:\.\d+){1,2})\.(exe|zip)$' -and $Matches[2] -ne $Version
    } | ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force; Write-Host "已刪除舊版：$($_.Name)" }
    Write-Host "完成：$setup" -ForegroundColor Green
    $sums | ForEach-Object { Write-Host $_ }
} finally {
    Remove-Item $stage -Recurse -Force -ErrorAction SilentlyContinue
}
