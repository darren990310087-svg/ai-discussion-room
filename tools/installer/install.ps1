# AI協作討論室 安裝程式（由安裝檔自動執行）
# 安全設計：
#  - 只裝在目前使用者自己的資料夾（%LOCALAPPDATA%\Programs），不需要系統管理員權限、不改系統設定
#  - 不會上網下載任何東西；安裝前先比對安裝內容的 SHA-256，被竄改就拒絕安裝
#  - 不會更改 PowerShell 執行原則（只有這一次執行時略過）
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -Name Dpi -Namespace W -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
[W.Dpi]::SetProcessDPIAware() | Out-Null
[System.Windows.Forms.Application]::EnableVisualStyles()

$Name = "AI協作討論室"
$Version = "__VERSION__"
$Expected = "__SHA256__"
$Payload = Join-Path $PSScriptRoot "payload.zip"
$Dest = Join-Path $env:LOCALAPPDATA "Programs\ClaudeMuseArena"
$Exe = Join-Path $Dest "app\ClaudeMuseArena.exe"

function Show-Box($text, $buttons = "OK", $icon = "Information") {
    [System.Windows.Forms.MessageBox]::Show($text, "$Name 安裝程式", $buttons, $icon)
}

try {
    if ([Environment]::OSVersion.Version.Major -lt 10 -or -not [Environment]::Is64BitOperatingSystem) {
        Show-Box "這個程式需要 64 位元的 Windows 10 或 Windows 11。" "OK" "Error" | Out-Null; exit 1
    }
    if ((Get-FileHash $Payload -Algorithm SHA256).Hash -ne $Expected) {
        Show-Box "安裝檔內容驗證失敗（可能下載不完整或被修改過），為了安全已停止安裝。`n請向提供者重新取得安裝檔。" "OK" "Error" | Out-Null; exit 1
    }
    $msg = "要安裝 $Name $Version 嗎？`n`n安裝位置：$Dest`n（只裝在你的使用者資料夾，不需要系統管理員權限）"
    if ((Show-Box $msg "YesNo" "Question") -ne "Yes") { exit 0 }

    while (Get-Process ClaudeMuseArena -ErrorAction SilentlyContinue) {
        if ((Show-Box "$Name 正在執行中。請在螢幕右下角的 App 圖示按右鍵，選「結束」，再按「重試」。" "RetryCancel" "Warning") -ne "Retry") { exit 0 }
    }

    # 舊版先改名，新版放好才刪：被占用時改名會失敗，但一個檔案都不會少（你的討論紀錄與設定放在別處，不會被動到）
    $Old = "$Dest\app_old"
    if ((Test-Path "$Dest\app") -and (Test-Path $Old)) { Remove-Item $Old -Recurse -Force }
    while (Test-Path "$Dest\app") {
        try { Rename-Item "$Dest\app" "app_old" }
        catch {
            if ((Show-Box "舊版的資料夾還在使用中，現在不能更新。舊版沒有被改動。`n`n請先關掉從 App 打開的檔案（例如 PowerPoint、Word、Excel），再按「重試」。" "RetryCancel" "Warning") -ne "Retry") { exit 0 }
        }
    }
    try {
        New-Item -ItemType Directory -Force $Dest | Out-Null
        Add-Type -AssemblyName System.IO.Compression.FileSystem   # 不用 Expand-Archive：從新版 PowerShell 啟動時會抓錯版本
        [IO.Compression.ZipFile]::ExtractToDirectory($Payload, "$Dest\app")
    } catch {
        if (Test-Path $Old) {   # 沒裝成：把舊版放回去
            if (Test-Path "$Dest\app") { Remove-Item "$Dest\app" -Recurse -Force }
            Rename-Item $Old "app"
        }
        throw
    }
    Remove-Item $Old -Recurse -Force -ErrorAction SilentlyContinue
    Copy-Item (Join-Path $PSScriptRoot "uninstall.ps1") (Join-Path $Dest "uninstall.ps1") -Force
    Get-ChildItem $Dest -Recurse -File | Unblock-File

    # 開始功能表 + 桌面捷徑
    $ws = New-Object -ComObject WScript.Shell
    $places = @([Environment]::GetFolderPath("Programs"), [Environment]::GetFolderPath("Desktop"))
    foreach ($dir in $places) {
        Remove-Item (Join-Path $dir "AI 協作競技場.lnk") -Force -ErrorAction SilentlyContinue   # 改名前的捷徑
        $lnk = $ws.CreateShortcut((Join-Path $dir "$Name.lnk"))
        $lnk.TargetPath = $Exe
        $lnk.WorkingDirectory = Split-Path $Exe
        $lnk.IconLocation = "$Exe,0"
        $lnk.Description = "Claude × ChatGPT × Gemini × Grok × Mistral × GitHub Copilot 一起討論、一起寫程式"
        $lnk.Save()
    }

    # 讓它出現在「設定 → 應用程式」，可以正常解除安裝
    $key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\ClaudeMuseArena"
    New-Item -Path $key -Force | Out-Null
    $size = [int]((Get-ChildItem $Dest -Recurse -File | Measure-Object Length -Sum).Sum / 1KB)
    $un = "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Dest\uninstall.ps1`""
    $vals = @{ DisplayName = $Name; DisplayVersion = $Version; Publisher = "AI協作討論室"; DisplayIcon = "$Exe,0"
               InstallLocation = $Dest; UninstallString = $un; QuietUninstallString = "$un -Quiet" }
    foreach ($k in $vals.Keys) { Set-ItemProperty -Path $key -Name $k -Value $vals[$k] }
    foreach ($k in "NoModify", "NoRepair") { Set-ItemProperty -Path $key -Name $k -Value 1 -Type DWord }
    Set-ItemProperty -Path $key -Name EstimatedSize -Value $size -Type DWord

    $done = "安裝完成！桌面和開始功能表都有「$Name」。`n`n第一次使用：在卡片上按「安裝並登入」，分別登入你要用的 AI（各用自己的帳號，App 不會碰到你的密碼）。`n`n要現在開啟嗎？"
    if ((Show-Box $done "YesNo" "Information") -eq "Yes") { Start-Process $Exe -WorkingDirectory (Split-Path $Exe) }
} catch {
    Show-Box "安裝失敗：$($_.Exception.Message)" "OK" "Error" | Out-Null
    exit 1
}
