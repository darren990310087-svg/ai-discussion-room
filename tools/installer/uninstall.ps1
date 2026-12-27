# AI協作討論室 解除安裝（從「設定 → 應用程式」呼叫）
param([switch]$Quiet)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -Name Dpi -Namespace W -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
[W.Dpi]::SetProcessDPIAware() | Out-Null
[System.Windows.Forms.Application]::EnableVisualStyles()

$Name = "AI協作討論室"
$Dest = Join-Path $env:LOCALAPPDATA "Programs\ClaudeMuseArena"
$Data = Join-Path $env:APPDATA "ClaudeMuseArena"
function Show-Box($text, $buttons = "OK", $icon = "Information") {
    [System.Windows.Forms.MessageBox]::Show($text, "解除安裝 $Name", $buttons, $icon)
}

try {
    if (-not $Quiet -and (Show-Box "確定要解除安裝 $Name 嗎？" "YesNo" "Question") -ne "Yes") { exit 0 }
    while (Get-Process ClaudeMuseArena -ErrorAction SilentlyContinue) {
        if ($Quiet) { exit 1 }
        if ((Show-Box "$Name 正在執行中。請在螢幕右下角的 App 圖示按右鍵，選「結束」，再按「重試」。" "RetryCancel" "Warning") -ne "Retry") { exit 0 }
    }
    $wipeData = $false
    if (-not $Quiet -and (Test-Path $Data)) {
        $wipeData = (Show-Box "也要刪除你的討論紀錄和設定嗎？`n（選「否」會保留，之後重新安裝還能看到）`n`n位置：$Data" "YesNo" "Question") -eq "Yes"
    }
    foreach ($dir in [Environment]::GetFolderPath("Programs"), [Environment]::GetFolderPath("Desktop")) {
        $l = Join-Path $dir "$Name.lnk"
        if (Test-Path $l) { Remove-Item $l -Force }
    }
    Remove-Item "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\ClaudeMuseArena" -Recurse -Force -ErrorAction SilentlyContinue
    # 只刪除安裝資料夾本身（固定位置，不會刪到別的東西）
    if ((Test-Path $Dest) -and (Split-Path $Dest -Leaf) -eq "ClaudeMuseArena") { Remove-Item $Dest -Recurse -Force }
    if ($wipeData -and (Split-Path $Data -Leaf) -eq "ClaudeMuseArena") { Remove-Item $Data -Recurse -Force }
    if (-not $Quiet) { Show-Box "$Name 已解除安裝。" | Out-Null }
} catch {
    if (-not $Quiet) { Show-Box "解除安裝時發生問題：$($_.Exception.Message)" "OK" "Error" | Out-Null }
    exit 1
}
