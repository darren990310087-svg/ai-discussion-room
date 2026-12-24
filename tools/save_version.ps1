# 把目前的原始碼存一版到 Git：改壞了可以回到任何一版。打包時會自動執行；存不成只提醒，不會擋住打包。
param([string]$Message)
$ErrorActionPreference = "Continue"   # git 把一般訊息寫到 stderr，不能當成錯誤
$git = @("$env:ProgramFiles\Git\cmd\git.exe", (Get-Command git -ErrorAction SilentlyContinue).Source) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
$root = Split-Path $PSScriptRoot
if (-not $git) { Write-Host "這台電腦沒有 Git，這一版的原始碼沒有另外存檔" -ForegroundColor Yellow; exit 0 }
if (-not (Test-Path "$root\.git")) {
    & $git -C $root init -q -b main
    # 換行照原樣存：批次檔的換行被改掉，中文會變亂碼。名字只用在這個資料夾，不放個人資料
    foreach ($x in @("core.autocrlf", "false"), @("core.quotepath", "false"), @("user.name", "AI協作討論室"), @("user.email", "local@localhost")) { & $git -C $root config $x[0] $x[1] }
}
& $git -C $root add -A
& $git -C $root diff --cached --quiet
if ($LASTEXITCODE -eq 0) { Write-Host "原始碼跟上一版一樣，不用再存"; exit 0 }
& $git -C $root commit -q -m $Message
if ($LASTEXITCODE) { Write-Host "原始碼沒有存進 Git，請檢查一下" -ForegroundColor Yellow } else { Write-Host "已存一版原始碼：$Message" -ForegroundColor Green }
exit 0
