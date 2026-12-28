# 跑全部測試：每個都用自己的暫存資料夾（不碰真正的設定和紀錄），有任何一個沒過就回傳 1
$app = $PSScriptRoot; $tmp = Join-Path $env:TEMP ("cma_test_" + [guid]::NewGuid().ToString("N"))
$env:PYTHONIOENCODING = "utf-8"; $env:PYTHONUTF8 = "1"; $env:PYTHONDONTWRITEBYTECODE = "1"; $env:PYTHONPATH = Join-Path $PSScriptRoot "guard"
$heavy = "draw_test.py", "site_test.py", "bigproj_test.py", "all_test.py"   # 會開很多瀏覽器，一個就用掉 2～3 個核心：最多同時跑 2 個，不然互相拖到逾時
$slow = $heavy + "rsi_test.py", "data_test.py"   # 久的先開始，才不會最後只剩一兩個在跑。shortcut: 照 2026-12-28 量到的排，有新的慢測試時再加
$todo = [Collections.Generic.Queue[object]]::new(); Get-ChildItem $app -Filter *_test.py | Sort-Object { $i = $slow.IndexOf($_.Name); if ($i -lt 0) { 99 } else { $i } }, Name | ForEach-Object { $todo.Enqueue($_) }
$run = @(); $bad = @(); $again = @(); $checked = 0; $n = $todo.Count
$jobs = if ($env:CMA_JOBS) { [int]$env:CMA_JOBS } else { 6 }   # 電腦正在忙（例如開著遊戲）時設小一點
$keep = $env:APPDATA, $env:TEMP, $env:TMP
try {
    while ($todo.Count -or $run -or $again) {
        # 同時跑沒過的，可能只是電腦太忙而逾時：全部跑完後一個一個單獨再跑一次，還是沒過才算失敗
        $alone = -not $todo.Count -and -not $run
        if ($alone) { $t, $again = $again; $again = @($again | Where-Object { $_ }); $todo.Enqueue($t) }
        $later = @()
        while ($todo.Count -and $run.Count -lt $jobs) {
            $t = $todo.Dequeue()
            if ($t.Name -in $heavy -and @($run | Where-Object { $_.name -in $heavy }).Count -ge 2) { $later += $t; continue }
            $d = Join-Path $tmp ($t.BaseName + $(if ($alone) { "_2" })); New-Item -ItemType Directory -Force "$d\ad", "$d\tmp" | Out-Null
            $env:APPDATA = "$d\ad"; $env:TEMP = $env:TMP = "$d\tmp"
            $p = Start-Process py -ArgumentList "`"$($t.FullName)`"" -WorkingDirectory $d -PassThru -WindowStyle Hidden -RedirectStandardOutput "$d\out.txt" -RedirectStandardError "$d\err.txt"
            $null = $p.Handle   # 沒有先取 Handle 會讀不到結束代碼
            $run += [pscustomobject]@{ p = $p; d = $d; name = $t.Name; file = $t; alone = $alone; at = Get-Date }
        }
        if ($later) { $rest = @($later) + $todo.ToArray(); $todo.Clear(); $rest | ForEach-Object { $todo.Enqueue($_) } }   # 先讓別的跑，輪到時還是排最前面
        $env:APPDATA, $env:TEMP, $env:TMP = $keep
        Start-Sleep -Milliseconds 200
        $done = @($run | Where-Object { $_.p.HasExited -or ((Get-Date) - $_.at).TotalSeconds -gt 600 })
        foreach ($r in $done) {
            if (-not $r.p.HasExited) { taskkill /T /F /PID $r.p.Id | Out-Null }
            $r.p.WaitForExit(); if (-not $r.alone) { $checked++ }; $out = ""; $secs = [int]((Get-Date) - $r.at).TotalSeconds; if ($secs -gt 20) { Write-Host "（$($r.name) 跑了 $secs 秒）" }
            for ($k = 0; $k -lt 25; $k++) {   # 剛結束時輸出檔可能還被占用，等一下再讀
                try { $out = [IO.File]::ReadAllText("$($r.d)\out.txt") + [IO.File]::ReadAllText("$($r.d)\err.txt"); break } catch { $out = "FAIL 讀不到輸出"; Start-Sleep -Milliseconds 200 }
            }
            if ($r.p.ExitCode -ne 0 -or $out -cmatch "FAIL ") {
                if (-not $r.alone -and $out -cnotmatch "啟動真的 AI") { $again += $r.file; Write-Host "$($r.name) 沒過，等一下單獨再跑一次：$(($out -split "`n" | Where-Object { $_ -cmatch "FAIL |Error" } | Select-Object -First 1))"; continue }
                $bad += $r.name; Write-Host "沒過：$($r.name)`n$($out.Substring([Math]::Max(0, $out.Length - 1200)))" -ForegroundColor Red
            } elseif ($r.alone) { Write-Host "$($r.name) 單獨跑通過" }
        }
        $run = @($run | Where-Object { $done -notcontains $_ })
    }
} finally { $env:PYTHONPATH = $null; $env:APPDATA, $env:TEMP, $env:TMP = $keep; Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue }
if ($n -lt 47 -or $checked -ne $n) { Write-Host "測試沒有全部跑到（$checked / $n）" -ForegroundColor Red; exit 1 }
if ($bad) { Write-Host "測試 $n 個，沒過 $($bad.Count) 個：$($bad -join '、')" -ForegroundColor Red; exit 1 }
Write-Host "測試 $n 個，全部通過" -ForegroundColor Green
exit 0
