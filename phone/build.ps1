# 做手機 App 的安裝檔（APK）。用 Google 官方的 Android 工具，不需要 Android Studio。
# 用法：pwsh phone\build.ps1 [-Version 1.0]。改版時 AndroidManifest.xml 的 versionCode 和 app\phone.py 的 APK 都要加 1，手機連上電腦時才會自動更新。
param([string]$Tools = "$env:USERPROFILE\android-build-tools", [string]$Version = "1.0")
$ErrorActionPreference = 'Stop'
$bt = "$Tools\bt\android-16"; $jar = "$Tools\pf\android-36\android.jar"
$qr = "$Tools\zxing\core-3.5.3.jar"   # 辨識 QR 碼的 ZXing（Apache 2.0），來自 Maven Central 的 com.google.zxing:core
if ((Get-FileHash $qr).Hash -ne '8D8064C1636FDAEF7189DD9055C7D59950A8940A12F2293956446EC3C109FD82') { throw "ZXing 的檔案不對：$qr" }
$jdk = ((& java -XshowSettings:properties -version 2>&1 | ForEach-Object { "$_" }) -match 'java\.home' -split '= ')[1].Trim()
function Invoke-Step([string]$exe) { & $exe @args; if ($LASTEXITCODE) { throw "$(Split-Path $exe -Leaf) 失敗（$LASTEXITCODE）" } }

# Android 工具看不懂中文路徑，先複製到暫存資料夾再做
$w = Join-Path $env:TEMP "aidiscuss-apk-$PID"
New-Item -ItemType Directory -Force "$w\classes", "$w\dex", "$w\gen" | Out-Null
try {
    Copy-Item "$PSScriptRoot\*" $w -Recurse
    Invoke-Step "$bt\aapt2.exe" compile --dir "$w\res" -o "$w\res.zip"
    Invoke-Step "$bt\aapt2.exe" link -I $jar --manifest "$w\AndroidManifest.xml" --version-name $Version -o "$w\a.apk" "$w\res.zip"
    Invoke-Step "$jdk\bin\javac.exe" --release 11 -encoding UTF-8 -cp "$jar;$qr" -d "$w\classes" "$w\MainActivity.java" "$w\Scan.java"
    Invoke-Step "$jdk\bin\java.exe" -cp "$bt\lib\d8.jar" com.android.tools.r8.D8 --release --min-api 30 --lib $jar --output "$w\dex" $qr (Get-ChildItem "$w\classes" -Recurse -Filter *.class).FullName
    Invoke-Step "$jdk\bin\jar.exe" -uf0 "$w\a.apk" -C "$w\dex" classes.dex
    Invoke-Step "$bt\zipalign.exe" -f 4 "$w\a.apk" "$w\b.apk"

    # 簽章用的金鑰放在專案外面，不會被打包出去。弄丟的話，手機要先移除舊版才能裝新版
    $key = "$Tools\sign\key.p12"; $pass = "$Tools\sign\pass.txt"
    if (-not (Test-Path $key)) {
        New-Item -ItemType Directory -Force "$Tools\sign" | Out-Null
        [IO.File]::WriteAllText($pass, [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(24)))
        Invoke-Step "$jdk\bin\keytool.exe" -genkeypair -keystore $key -storetype PKCS12 '-storepass:file' $pass -alias app -keyalg RSA -keysize 3072 -validity 12000 -dname "CN=AI Discuss"
    }
    $out = "$PSScriptRoot\..\release\AI協作討論室-手機版-v$Version.apk"
    Invoke-Step "$jdk\bin\java.exe" -jar "$bt\lib\apksigner.jar" sign --ks $key --ks-pass "file:$pass" --ks-key-alias app --v4-signing-enabled false --out "$w\c.apk" "$w\b.apk"
    Invoke-Step "$jdk\bin\java.exe" -jar "$bt\lib\apksigner.jar" verify --min-sdk-version 30 "$w\c.apk"
    Move-Item "$w\c.apk" $out -Force
    Copy-Item $out "$PSScriptRoot\..\app\ui\AI協作討論室-手機版.apk" -Force   # 跟著電腦版一起發送
    Get-Item $out | Select-Object Name, Length
}
finally { Remove-Item $w -Recurse -Force }
