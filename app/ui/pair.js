// 手機掃 QR 碼後看到的頁面。配對碼放在網址 # 後面：不會送到網路上
const code = (location.hash.match(/^#(\d{8})$/) || [])[1];
if (code) document.getElementById("go").href = `intent://pair?h=${encodeURIComponent(location.hostname)}&c=${code}#Intent;scheme=aidiscuss;package=tw.local.aidiscuss;end`;
else { document.getElementById("note").textContent = "這個網址少了配對碼，請回到電腦重新掃一次 QR 碼。"; document.getElementById("go").remove(); }
