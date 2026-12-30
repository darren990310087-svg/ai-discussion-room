const TOKEN = (location.hash.match(/t=([^&]+)/) || [])[1] || sessionStorage.getItem("t") || "";
sessionStorage.setItem("t", TOKEN);
history.replaceState(null, "", "/");

const $ = (id) => document.getElementById(id);
// 各家官方標誌（向量圖形來源：Simple Icons，CC0），只用來辨識是哪個 AI
const svgIcon = (d) => `<svg class="logo" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="${d}"/></svg>`;
const LOGO = {
  claude: svgIcon("m4.7144 15.9555 4.7174-2.6471.079-.2307-.079-.1275h-.2307l-.7893-.0486-2.6956-.0729-2.3375-.0971-2.2646-.1214-.5707-.1215-.5343-.7042.0546-.3522.4797-.3218.686.0608 1.5179.1032 2.2767.1578 1.6514.0972 2.4468.255h.3886l.0546-.1579-.1336-.0971-.1032-.0972L6.973 9.8356l-2.55-1.6879-1.3356-.9714-.7225-.4918-.3643-.4614-.1578-1.0078.6557-.7225.8803.0607.2246.0607.8925.686 1.9064 1.4754 2.4893 1.8336.3643.3035.1457-.1032.0182-.0728-.164-.2733-1.3539-2.4467-1.445-2.4893-.6435-1.032-.17-.6194c-.0607-.255-.1032-.4674-.1032-.7285L6.287.1335 6.6997 0l.9957.1336.419.3642.6192 1.4147 1.0018 2.2282 1.5543 3.0296.4553.8985.2429.8318.091.255h.1579v-.1457l.1275-1.706.2368-2.0947.2307-2.6957.0789-.7589.3764-.9107.7468-.4918.5828.2793.4797.686-.0668.4433-.2853 1.8517-.5586 2.9021-.3643 1.9429h.2125l.2429-.2429.9835-1.3053 1.6514-2.0643.7286-.8196.85-.9046.5464-.4311h1.0321l.759 1.1293-.34 1.1657-1.0625 1.3478-.8804 1.1414-1.2628 1.7-.7893 1.36.0729.1093.1882-.0183 2.8535-.607 1.5421-.2794 1.8396-.3157.8318.3886.091.3946-.3278.8075-1.967.4857-2.3072.4614-3.4364.8136-.0425.0304.0486.0607 1.5482.1457.6618.0364h1.621l3.0175.2247.7892.522.4736.6376-.079.4857-1.2142.6193-1.6393-.3886-3.825-.9107-1.3113-.3279h-.1822v.1093l1.0929 1.0686 2.0035 1.8092 2.5075 2.3314.1275.5768-.3218.4554-.34-.0486-2.2039-1.6575-.85-.7468-1.9246-1.621h-.1275v.17l.4432.6496 2.3436 3.5214.1214 1.0807-.17.3521-.6071.2125-.6679-.1214-1.3721-1.9246L14.38 17.959l-1.1414-1.9428-.1397.079-.674 7.2552-.3156.3703-.7286.2793-.6071-.4614-.3218-.7468.3218-1.4753.3886-1.9246.3157-1.53.2853-1.9004.17-.6314-.0121-.0425-.1397.0182-1.4328 1.9672-2.1796 2.9446-1.7243 1.8456-.4128.164-.7164-.3704.0667-.6618.4008-.5889 2.386-3.0357 1.4389-1.882.929-1.0868-.0062-.1579h-.0546l-6.3385 4.1164-1.1293.1457-.4857-.4554.0608-.7467.2307-.2429 1.9064-1.3114Z"),
  gpt: svgIcon("M22.2819 9.8211a5.9847 5.9847 0 0 0-.5157-4.9108 6.0462 6.0462 0 0 0-6.5098-2.9A6.0651 6.0651 0 0 0 4.9807 4.1818a5.9847 5.9847 0 0 0-3.9977 2.9 6.0462 6.0462 0 0 0 .7427 7.0966 5.98 5.98 0 0 0 .511 4.9107 6.051 6.051 0 0 0 6.5146 2.9001A5.9847 5.9847 0 0 0 13.2599 24a6.0557 6.0557 0 0 0 5.7718-4.2058 5.9894 5.9894 0 0 0 3.9977-2.9001 6.0557 6.0557 0 0 0-.7475-7.0729zm-9.022 12.6081a4.4755 4.4755 0 0 1-2.8764-1.0408l.1419-.0804 4.7783-2.7582a.7948.7948 0 0 0 .3927-.6813v-6.7369l2.02 1.1686a.071.071 0 0 1 .038.052v5.5826a4.504 4.504 0 0 1-4.4945 4.4944zm-9.6607-4.1254a4.4708 4.4708 0 0 1-.5346-3.0137l.142.0852 4.783 2.7582a.7712.7712 0 0 0 .7806 0l5.8428-3.3685v2.3324a.0804.0804 0 0 1-.0332.0615L9.74 19.9502a4.4992 4.4992 0 0 1-6.1408-1.6464zM2.3408 7.8956a4.485 4.485 0 0 1 2.3655-1.9728V11.6a.7664.7664 0 0 0 .3879.6765l5.8144 3.3543-2.0201 1.1685a.0757.0757 0 0 1-.071 0l-4.8303-2.7865A4.504 4.504 0 0 1 2.3408 7.872zm16.5963 3.8558L13.1038 8.364 15.1192 7.2a.0757.0757 0 0 1 .071 0l4.8303 2.7913a4.4944 4.4944 0 0 1-.6765 8.1042v-5.6772a.79.79 0 0 0-.407-.667zm2.0107-3.0231l-.142-.0852-4.7735-2.7818a.7759.7759 0 0 0-.7854 0L9.409 9.2297V6.8974a.0662.0662 0 0 1 .0284-.0615l4.8303-2.7866a4.4992 4.4992 0 0 1 6.6802 4.66zM8.3065 12.863l-2.02-1.1638a.0804.0804 0 0 1-.038-.0567V6.0742a4.4992 4.4992 0 0 1 7.3757-3.4537l-.142.0805L8.704 5.459a.7948.7948 0 0 0-.3927.6813zm1.0976-2.3654l2.602-1.4998 2.6069 1.4998v2.9994l-2.5974 1.4997-2.6067-1.4997Z"),
  gemini: svgIcon("M11.04 19.32Q12 21.51 12 24q0-2.49.93-4.68.96-2.19 2.58-3.81t3.81-2.55Q21.51 12 24 12q-2.49 0-4.68-.93a12.3 12.3 0 0 1-3.81-2.58 12.3 12.3 0 0 1-2.58-3.81Q12 2.49 12 0q0 2.49-.96 4.68-.93 2.19-2.55 3.81a12.3 12.3 0 0 1-3.81 2.58Q2.49 12 0 12q2.49 0 4.68.96 2.19.93 3.81 2.55t2.55 3.81"),
  grok: svgIcon("M9.27 15.29l7.978-5.897c.391-.29.95-.177 1.137.272.98 2.369.542 5.215-1.41 7.169-1.951 1.954-4.667 2.382-7.149 1.406l-2.711 1.257c3.889 2.661 8.611 2.003 11.562-.953 2.341-2.344 3.066-5.539 2.388-8.42l.006.007c-.983-4.232.242-5.924 2.75-9.383.06-.082.12-.164.179-.248l-3.301 3.305v-.01L9.267 15.292M7.623 16.723c-2.792-2.67-2.31-6.801.071-9.184 1.761-1.763 4.647-2.483 7.166-1.425l2.705-1.25a7.808 7.808 0 00-1.829-1A8.975 8.975 0 005.984 5.83c-2.533 2.536-3.33 6.436-1.962 9.764 1.022 2.487-.653 4.246-2.34 6.022-.599.63-1.199 1.259-1.682 1.925l7.62-6.815"),   // Grok 的官方標誌（Simple Icons 沒有收，形狀對照過維基百科上的）
  mistral: svgIcon("M17.143 3.429v3.428h-3.429v3.429h-3.428V6.857H6.857V3.43H3.43v13.714H0v3.428h10.286v-3.428H6.857v-3.429h3.429v3.429h3.429v-3.429h3.428v3.429h-3.428v3.428H24v-3.428h-3.43V3.429z"),
  copilot: svgIcon("M23.922 16.997C23.061 18.492 18.063 22.02 12 22.02 5.937 22.02.939 18.492.078 16.997A.641.641 0 0 1 0 16.741v-2.869a.883.883 0 0 1 .053-.22c.372-.935 1.347-2.292 2.605-2.656.167-.429.414-1.055.644-1.517a10.098 10.098 0 0 1-.052-1.086c0-1.331.282-2.499 1.132-3.368.397-.406.89-.717 1.474-.952C7.255 2.937 9.248 1.98 11.978 1.98c2.731 0 4.767.957 6.166 2.093.584.235 1.077.546 1.474.952.85.869 1.132 2.037 1.132 3.368 0 .368-.014.733-.052 1.086.23.462.477 1.088.644 1.517 1.258.364 2.233 1.721 2.605 2.656a.841.841 0 0 1 .053.22v2.869a.641.641 0 0 1-.078.256Zm-11.75-5.992h-.344a4.359 4.359 0 0 1-.355.508c-.77.947-1.918 1.492-3.508 1.492-1.725 0-2.989-.359-3.782-1.259a2.137 2.137 0 0 1-.085-.104L4 11.746v6.585c1.435.779 4.514 2.179 8 2.179 3.486 0 6.565-1.4 8-2.179v-6.585l-.098-.104s-.033.045-.085.104c-.793.9-2.057 1.259-3.782 1.259-1.59 0-2.738-.545-3.508-1.492a4.359 4.359 0 0 1-.355-.508Zm2.328 3.25c.549 0 1 .451 1 1v2c0 .549-.451 1-1 1-.549 0-1-.451-1-1v-2c0-.549.451-1 1-1Zm-5 0c.549 0 1 .451 1 1v2c0 .549-.451 1-1 1-.549 0-1-.451-1-1v-2c0-.549.451-1 1-1Zm3.313-6.185c.136 1.057.403 1.913.878 2.497.442.544 1.134.938 2.344.938 1.573 0 2.292-.337 2.657-.751.384-.435.558-1.15.558-2.361 0-1.14-.243-1.847-.705-2.319-.477-.488-1.319-.862-2.824-1.025-1.487-.161-2.192.138-2.533.529-.269.307-.437.808-.438 1.578v.021c0 .265.021.562.063.893Zm-1.626 0c.042-.331.063-.628.063-.894v-.02c-.001-.77-.169-1.271-.438-1.578-.341-.391-1.046-.69-2.533-.529-1.505.163-2.347.537-2.824 1.025-.462.472-.705 1.179-.705 2.319 0 1.211.175 1.926.558 2.361.365.414 1.084.751 2.657.751 1.21 0 1.902-.394 2.344-.938.475-.584.742-1.44.878-2.497Z"),
};
const LEGACY = { muse: { name: "Muse", L: "M" } };   // 已移除的 AI（舊紀錄仍能顯示）
const AIS = { claude: { name: "Claude", L: LOGO.claude }, gpt: { name: "ChatGPT", L: LOGO.gpt }, gemini: { name: "Gemini", L: LOGO.gemini }, copilot: { name: "GitHub Copilot", L: LOGO.copilot }, grok: { name: "Grok", L: LOGO.grok, shaky: true }, mistral: { name: "Mistral", L: LOGO.mistral, shaky: true } };   // 這裡的順序就是畫面上的順序
// 介面圖示：lucide（ISC 授權），同一個尺寸和線寬
const ICONS = {
  menu: ["M4 6h16", "M4 12h16", "M4 18h16"], plus: ["M5 12h14", "M12 5v14"], x: ["M18 6 6 18", "m6 6 12 12"], chev: ["m9 18 6-6-6-6"],
  folder: ["M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"],
  file: ["M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z", "M14 2v4a2 2 0 0 0 2 2h4", "M16 13H8", "M16 17H8"],
  rules: ["M9 2h6a1 1 0 0 1 1 1v2a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1Z", "M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2", "m9 14 2 2 4-4"],
  alert: ["m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z", "M12 9v4", "M12 17h.01"],
  refresh: ["M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8", "M21 3v5h-5", "M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16", "M8 16H3v5"],
  settings: ["M21 4h-7", "M10 4H3", "M21 12h-9", "M8 12H3", "M21 20h-5", "M12 20H3", "M14 2v4", "M8 10v4", "M16 18v4"],
  code: ["m16 18 6-6-6-6", "m8 6-6 6 6 6"],
  lock: ["M5 11h14a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2z", "M7 11V7a5 5 0 0 1 10 0v4"],
};
const ic = (n) => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${ICONS[n].map((d) => `<path d="${d}"/>`).join("")}</svg>`;
document.querySelectorAll("[data-ic]").forEach((el) => (el.innerHTML = ic(el.dataset.ic)));
// 系統訊息（含舊紀錄）裡的表情符號不顯示；AI 和使用者寫的內容不動
const plain = (s) => String(s ?? "").replace(/\p{Extended_Pictographic}\uFE0F?\s*/gu, "");
document.querySelectorAll("[data-logo]").forEach((el) => (el.innerHTML = LOGO[el.dataset.logo]));
let S = { user: null, config: {}, folder: "", current: null, poll: null, sel: { claude: { on: true, role: "architect", custom: "" }, gpt: { on: true, role: "devil", custom: "" }, gemini: { on: false, role: "pragmatic", custom: "" }, grok: { on: false, role: "devil", custom: "" }, mistral: { on: false, role: "pragmatic", custom: "" }, copilot: { on: false, role: "devil", custom: "" } }, answers: {}, data: null };
// 手機和窄視窗：歷史紀錄收成抽屜
function nav(open) { $("sidebar").classList.toggle("open", open); $("navBtn").setAttribute("aria-expanded", String(open)); }
$("navBtn").onclick = (e) => { e.stopPropagation(); nav(!$("sidebar").classList.contains("open")); };
document.addEventListener("click", (e) => { if (!e.target.closest("#sidebar")) nav(false); });
// 手機的返回鍵：先關打開的東西，都沒有才離開 App
window.phoneBack = () => {
  const m = [...document.querySelectorAll(".modal:not(.hidden)")].pop();
  if (m) { m.click(); if (m.isConnected) m.classList.add("hidden"); return true; }
  if ($("sidebar").classList.contains("open")) { nav(false); return true; }
  if (S.current) { showComposer(); return true; }
  return false;
};
const DEFAULT_SEL = JSON.parse(JSON.stringify(S.sel));
// 記住開新問題時的選項：存在 App 的資料夾（ui_prefs.json）。
// 不用 localStorage：App 每次啟動的連接埠都不同，瀏覽器會當成不同網站，存的東西會不見
// 每次存檔帶一個遞增的版本號：伺服器只收比上次新的，兩次存檔順序顛倒也不會被舊的蓋掉
const P = {
  data: {}, t: null, dirty: false, rev: Date.now() * 1000,
  get(k, d) { return this.data[k] !== undefined ? this.data[k] : d; },
  set(k, v) {
    this.data[k] = JSON.parse(JSON.stringify(v)); this.dirty = true; clearTimeout(this.t);
    this.t = setTimeout(() => this.flush(), 250);
  },
  body() { return JSON.stringify({ prefs: this.data, rev: ++this.rev }); },
  async flush() {
    clearTimeout(this.t); if (!this.dirty) return; this.dirty = false;
    try {
      const r = await fetch("/api/prefs", { method: "POST", headers: { "X-Token": TOKEN, "Content-Type": "application/json" }, body: this.body() });
      if (!r.ok) throw new Error();
      const el = $("prefsState"); if (el) { el.textContent = "✓ 已記住"; el.classList.add("saved"); clearTimeout(el._h); el._h = setTimeout(() => { el.textContent = "會記住這些選擇"; el.classList.remove("saved"); }, 1800); }
    } catch { this.dirty = true; this.t = setTimeout(() => this.flush(), 2000); }   // 沒存成功就稍後再試
  },
  // 關掉視窗時：還沒存的立刻送出（keepalive 讓視窗關了也會送到）
  flushNow() {
    if (!this.dirty) return; this.dirty = false; clearTimeout(this.t);
    try { fetch("/api/prefs", { method: "POST", keepalive: true, headers: { "X-Token": TOKEN, "Content-Type": "application/json" }, body: this.body() }); } catch { }
  },
};
addEventListener("pagehide", () => P.flushNow());
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") P.flushNow(); });

const REMOTE = () => !!S.config.remote;   // 手機連進來的：同一套畫面，只能在電腦上做的事藏起來（伺服器那邊也擋）
// 連不上、等太久（ms）、傳到一半斷線，都丟 TypeError：畫面靠這個分辨是斷線還是伺服器說不行
async function api(path, body, ms) {
  const r = await fetch(path, { signal: ms ? AbortSignal.timeout(ms) : undefined, method: body === undefined ? "GET" : "POST", headers: { "X-Token": TOKEN, "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) }).catch((e) => { throw new TypeError(e.message); });
  const j = await r.json().catch(() => { if (r.ok) throw new TypeError("連線中斷"); return {}; });
  if (!r.ok) throw Object.assign(new Error(j.error || r.statusText), { code: j.code, files: j.files });
  return j;
}
function toast(msg, bad) { const t = $("toast"); t.textContent = plain(msg); t.classList.toggle("bad", !!bad); t.classList.add("show"); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("show"), bad ? 6000 : 3200); }
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n) => (n >= 1000 ? (n / 1000).toFixed(1) + "k" : String(n));
// 外面的網頁一律用電腦的預設瀏覽器打開：看得到下載進度，也是使用者平常登入的那個
function openExternal(url) {
  if (REMOTE()) { location.href = url; return; }   // 手機 App 會改用手機的瀏覽器打開
  api("/api/open-url", { url }).then(() => toast("已在瀏覽器打開"), (e) => toast(e.message, true));
}
document.addEventListener("click", (e) => { const b = e.target.closest("[data-open]"); if (b) { e.preventDefault(); e.stopPropagation(); openExternal(b.dataset.open); } });

function md(src) {
  const blocks = [];
  let s = esc(src).replace(/```(\w*)\n?([\s\S]*?)```/g, (_, l, c) => { blocks.push(`<pre><code>${c}</code></pre>`); return `\u0000${blocks.length - 1}\u0000`; });
  s = s.replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
  const out = []; let list = null;
  for (const line of s.split("\n")) {
    const ul = line.match(/^\s*[-*•]\s+(.*)/), ol = line.match(/^\s*(\d+)[.)、]\s+(.*)/), h = line.match(/^#{1,4}\s+(.*)/);
    if (ul || ol) { const tag = ul ? "ul" : "ol"; if (list !== tag) { if (list) out.push(`</${list}>`); out.push(`<${tag}>`); list = tag; } out.push(ul ? `<li>${ul[1]}</li>` : `<li value="${ol[1]}">${ol[2]}</li>`); continue; }
    if (list) { out.push(`</${list}>`); list = null; }
    if (h) out.push(`<h4>${h[1]}</h4>`); else if (line.trim()) out.push(`<p>${line}</p>`);
  }
  if (list) out.push(`</${list}>`);
  return out.join("").replace(/\u0000(\d+)\u0000/g, (_, i) => blocks[i]);
}

// =============== 啟動（不需要登入）===============
async function boot() {
  for (let i = 0; i < 20; i++) {
    try {
      const st = await api("/api/state?fast=1");   // 不等登入檢查，畫面先出來
      S.config = st.config; S.apk = st.config.apk; S.run = st.config.run; document.body.classList.toggle("remote", REMOTE());
      if (st.user) { enterMain(st.user); return refreshReady(); }
    } catch (e) { if (e.code === "unpaired") { $("bootSplash").querySelector("span").textContent = e.message; return; } }
    await new Promise((r) => setTimeout(r, 400));
  }
  $("bootSplash").querySelector("span").textContent = "App 沒有回應，請關掉再重新打開";
}
// 開啟時還在檢查登入的 AI：查完後更新卡片
async function refreshReady() {
  const pending = () => Object.values(S.config.ready || {}).some((v) => v === null);
  for (let i = 0; pending() && i < 60; i++) {
    await new Promise((r) => setTimeout(r, i ? 1000 : 300));
    try { const st = await api("/api/state?fast=1"); S.config = st.config; } catch { }
  }
  renderAiCards(); loadInfo();
}

async function enterMain(user) {
  S.user = user;
  $("mainView").classList.remove("hidden"); $("bootSplash").classList.add("gone");
  $("me").innerHTML = `${user.picture ? `<img src="${esc(user.picture)}" referrerpolicy="no-referrer">` : `<div class="avatar sm user">${esc((user.name || "?")[0])}</div>`}
    <div class="n">${esc(user.name)}<small>${esc(user.email)}</small></div>
    <button class="icon-btn" id="settingsBtn" title="設定" aria-label="設定">${ic("settings")}</button>`;
  $("settingsBtn").onclick = openSettings;
  applyPrefs(S.config.ui_prefs || {});
  loadHistory(); loadInfo(); devUI(); rulesUI();
  if (S.config.config_bad) toast(`設定檔壞掉了，已改用預設值，AI 模型和規則檔要重新設定。原本的檔案留在 App 資料夾：${S.config.config_bad}`, true);
  if (S.config.rebuild_failed) toast("上次重新打包失敗，已自動換回原本的版本（詳細紀錄在 App 資料夾的 rebuild.log）", true);
  const ready = Object.values(S.config.ready || {}).filter(Boolean).length;
  if (ready < 2 && !Object.values(S.config.ready || {}).includes(null)) toast("每個 AI 要各自登入：按 AI 卡片上的「登入」按鈕");
}

// 套用記住的選項（沒有記住的就用設定裡的預設值）
function applyPrefs(p) {
  P.data = { ...p };
  S.sel = JSON.parse(JSON.stringify(DEFAULT_SEL));
  for (const k in AIS) if (p.sel?.[k]) S.sel[k] = { ...S.sel[k], ...p.sel[k] };
  S.auto = Object.assign({ on: false, pct: 5, tok: 30000, max: 5 }, p.auto || {});
  $("optClarify").checked = P.get("clarify", true);
  $("optRounds").value = P.get("rounds", S.config.max_rounds);
  setRadio("qMode", P.get("qMode", S.config.quota_mode === "tokens" ? "tokens" : "percent"));
  $("optEndless").checked = P.get("endless", false);
  $("optDrop").checked = P.get("drop", true);
  renderAiCards(); autoUI(); webUI(); endlessUI();
}
function endlessUI() {   // 無限討論：不限輪數，只有按停止、或額度到上限才會停
  const on = $("optEndless").checked;
  $("endlessHint").classList.toggle("hidden", !on);
  $("roundsWrap").classList.toggle("hidden", on);   // 無限討論不看輪數
}
$("optDrop").onchange = () => P.set("drop", $("optDrop").checked);
$("optEndless").onchange = () => { P.set("endless", $("optEndless").checked); endlessUI(); };

$("optClarify").onchange = () => P.set("clarify", $("optClarify").checked);
// 數字欄位邊打就邊記（不用等游標離開欄位，直接關 App 也記得住）
// 輪數超過上限就改回上限：電腦端本來就只跑到上限，畫面不能顯示跑不到的數字（用 capture：要比各格自己的處理先做）
for (const ev of ["input", "change"]) document.addEventListener(ev, ({ target: x }) => {
  if (!/^((opt|ext|dir|code|doc|rsi)Rounds|sReview)$/.test(x.id)) return;
  if (+x.value > +x.max) x.value = x.max;
  else if (ev === "change" && !(x.value && Number.isInteger(+x.value) && +x.value >= +x.min)) x.value = x.value && Math.round(+x.value) >= +x.min ? Math.round(+x.value) : x.defaultValue || Math.min(S.config.max_rounds, +x.max);
}, true);
$("optRounds").oninput = $("optRounds").onchange = () => { const v = Math.round(+$("optRounds").value); if (v >= 1 && v <= 8) P.set("rounds", v); };
$("prefsReset").onclick = async () => {
  if (!confirm("把開新問題的選項（參與的 AI、身份、討論和寫程式的上限、流程、額度、上網）恢復成預設值？")) return;
  clearTimeout(P.t); P.dirty = false;
  try { await api("/api/prefs", { reset: true }); await refreshConfig(); applyPrefs({}); rulesUI(); toast("已恢復預設選項"); } catch (e) { toast(e.message, true); }
};

// =============== 上網查資料 ===============
// 開關與方式會記住。ego 沒裝就不能選 ego，並提示怎麼裝
function webUI() {
  const ego = !!S.config.ego, on = P.get("web", true);
  let eng = P.get("webEng", "builtin");
  if (eng === "ego" && !ego) eng = "builtin";
  $("optWeb").checked = on; setRadio("webEng", eng);
  const egoIn = document.querySelector('input[name="webEng"][value="ego"]');
  egoIn.disabled = !ego; $("webEgoLbl").classList.toggle("disabled", !ego);
  $("webEgoLbl").title = ego ? "由 App 用 ego lite 瀏覽器搜尋（Bing）並讀網頁，把查到的內容交給 AI。只開搜尋結果裡的公開網頁；建議在 ego 裡新增一個名稱含「AI」的設定檔，App 會自動改用它，查資料就不會帶著你的登入狀態" : "這台電腦沒有安裝 ego lite（https://lite.ego.app/），裝好並完成首次設定，再切回 App 就能選";
  const sync = () => {
    const w = $("optWeb").checked, e = getRadio("webEng");
    if (P.get("web", true) !== w) P.set("web", w);
    if (e && P.get("webEng", "builtin") !== e && (ego || e !== "ego")) P.set("webEng", e);
    $("webHint").innerHTML = (S.config.admin ? `<b class="low-t">App 現在是用系統管理員身分執行，有些網頁會打不開。請關掉 App，再用一般方式打開。</b> ` : "") + (w ? "" : "由 App 判斷，需要時才自己打開。完全不要上網，在問題裡寫「不要上網」。") + (!S.config.ego ? `這台電腦沒有安裝 ego，只能用 AI 內建搜尋 <button class="link-btn link" type="button" data-open="https://lite.ego.app/">安裝 ego</button>` : e === "ego" ? "由 App 用 ego 查好再交給 AI" : "");
  };
  $("optWeb").onchange = sync; document.querySelectorAll('input[name="webEng"]').forEach((r) => (r.onchange = sync)); sync();
}
// 主畫面即時更新，電腦和手機互相看得到對方做了什麼：歷史清單、開著的對話、AI 狀態每 5 秒看一次；額度要叫出每個 AI 的程式，所以久一點
$("phoneUpdate").onclick = $("reBtn").onclick = $("offBtn").onclick = () => { location.href = "aidiscuss://reconnect?v=" + S.config.apk; };   // 手機 App 會攔下來處理
$("phoneUnpair").onclick = () => { location.href = "aidiscuss://unpair"; };
$("phoneOptions").onclick = () => { location.href = "aidiscuss://options"; };
// 手機沒連上時蓋住舊畫面，免得以為還連著；離開畫面就先蓋住，回來確定連上才打開
function offline(on) {
  on = on || (REMOTE() && document.hidden);
  $("offCover").classList.toggle("hidden", !on);   // 電腦上不會顯示（phone-only）
  if (!!S.offline === on) return;
  S.offline = on; if (!on) S.tickAt = 0;
  if (!REMOTE()) toast(on ? "暫時連不上 App，正在自動重試…" : "已重新連上", on);
}
async function live() {
  if (!S.user || document.hidden || S.living) return;
  S.living = true;
  try {
    const { config } = await api("/api/state?fast=1", undefined, REMOTE() ? 6000 : 0), sig = JSON.stringify(config);   // 電腦關機時手機不會馬上知道，要自己設時限
    offline(false);
    if (REMOTE() && config.run !== S.run && !S.current && !$("topic").value.trim() && !document.querySelector(".modal:not(.hidden)")) {   // 電腦換過新版：手上沒在忙才更新
      const newer = config.apk > S.apk; S.run = config.run; S.apk = config.apk;
      if (newer) location.href = "aidiscuss://update?v=" + config.apk; else location.reload();
      return;
    }
    if (sig !== S.liveSig && !(Date.now() - S.touchAt < 15000 && document.activeElement?.closest("#composer :is(input,select)"))) {   // 正在打字或選東西：等下次再換
      S.liveSig = sig; S.config = config; renderAiCards(); webUI();   // 開新問題的選項（參與的 AI、輪數…）和設定，電腦和手機各記各的，不同步
    }
    loadHistory(); if (Date.now() - S.infoAt > (REMOTE() ? 120000 : 300000)) loadInfo();
  } catch (e) {
    if (REMOTE() || e instanceof TypeError) offline(true);   // App 沒開時，手機收到的是 Tailscale 回的錯誤，不是連線失敗
  } finally { S.living = false; }
}
setInterval(live, 5000); document.addEventListener("visibilitychange", () => { if (REMOTE() && document.hidden) offline(true); live(); });
for (const t of ["pointerdown", "keydown"]) document.addEventListener(t, () => (S.touchAt = Date.now()), true);
// 切回 App 時重新看一次有沒有 ego：剛裝好馬上能選、剛移除馬上不能選
addEventListener("focus", async () => {
  try { const { ego } = (await api("/api/state?fast=1")).config; if (S.config.ego !== ego) { S.config.ego = ego; webUI(); } } catch { }
});

// =============== AI 選擇卡 ===============
const INSTALL_INFO = {
  claude: "Anthropic 官方的 Claude Code",
  gpt: "OpenAI 官方的 Codex",
  gemini: "Google 官方的 Antigravity CLI（agy）",
  grok: "xAI 官方的 Grok Build（grok）",
  mistral: "Mistral 官方的 Vibe",
  copilot: "GitHub 官方的 Copilot CLI",
};
function loginLabel(id) {
  const st = S.config.cli?.[id] || {};
  const n = AIS[id].name;
  if (!st.found) return `安裝並登入 ${n}`;
  return st.logged ? `重新登入 ${n}` : `登入 ${n}`;
}
function linkBtn(id) {
  const st = S.config.cli?.[id];
  if (!st?.mode || REMOTE()) return "";
  const short = !st.found ? "安裝並登入" : st.logged ? "重新登入" : "登入";   // 卡片窄：不重複 AI 名稱，每張卡的按鈕才對得齊
  return `<div class="link-row"><button class="link-btn ${st.logged ? "" : "primary"}" data-link="${id}" title="${esc(loginLabel(id))}">${short}</button>${st.logged ? `<button class="link-btn" data-logout="${id}" title="登出 ${AIS[id].name}">登出</button>` : ""}</div>`;
}
const LOGOUT_NOTE = (id) => `登出的是這台電腦上 ${INSTALL_INFO[id]} 的帳號，你在別的地方用它時也要重新登入。`;
async function logoutAI(id, btn) {
  const name = AIS[id].name;
  if (!confirm(`要登出 ${name} 嗎？\n\n${LOGOUT_NOTE(id)}`)) return;
  btn.disabled = true; btn.textContent = "登出中…"; clearInterval(S.loginWatch[id]);
  try { await api("/api/ai-logout", { ai: id }); delete S.info[id]; toast(`${name} 已登出`); } catch (e) { toast(e.message, true); }
  const st = await api("/api/state").catch(() => null); if (st) S.config = st.config;
  renderAiCards(); authStatus();
}
async function linkAI(id) {
  const st = S.config.cli?.[id] || {}, name = AIS[id].name;
  if (!st.found && !confirm(`${name} 需要先安裝 ${INSTALL_INFO[id]}。\n\n會開一個登入視窗：自動安裝，然後打開瀏覽器讓你登入 ${st.account}。\n（每個 AI 各自登入，App 不會碰到你的密碼。）\n\n登入完成後，卡片會自動變成「已就緒」。繼續？`)) return;
  if (st.logged && !confirm(`要重新登入 ${name} 的 ${st.account}嗎？\n\n按「確定」後會先登出現在的帳號，再打開瀏覽器登入。中途取消的話，會維持登出。\n\n${LOGOUT_NOTE(id)}`)) return;
  openLoginWindow(id, st.found ? "login" : "install", !!st.logged);
}
// ---- App 內的登入視窗：顯示安裝 / 登入的進度，不跳黑色終端機 ----
const LG = { id: null, since: 0, t: null, opened: new Set() };
async function openLoginWindow(id, mode, relogin) {   // relogin：使用者確認過要換帳號，後端才會先登出
  const st = S.config.cli?.[id] || {}, name = AIS[id].name;
  clearInterval(LG.t);
  Object.assign(LG, { run: (LG.run || 0) + 1, id, mode, since: 0, html: "", opened: new Set(), wasReady: !!S.config.ready?.[id] });
  $("loginTitle").textContent = (mode === "install" ? "安裝並登入 " : "登入 ") + name;
  $("loginLogo").className = `avatar sm ${id}`; $("loginLogo").innerHTML = AIS[id].L;
  $("loginHint").textContent = mode === "install"
    ? `正在安裝 ${INSTALL_INFO[id]}，裝好後登入畫面會自動彈出來，請在瀏覽器登入你的 ${st.account}。App 不會碰到你的密碼。`
    : `登入畫面會自動彈出來，請在瀏覽器登入你的 ${st.account}。如果沒有彈出來，按下面的「打開登入網頁」。App 不會碰到你的密碼。`;
  if (id === "mistral" && mode === "login") $("loginHint").textContent += " Mistral 的登入工具啟動比較慢，大約 20 秒後才會跳出來。";
  if (mode === "device") $("loginHint").textContent = "登入畫面會自動彈出來（沒有的話按「打開登入網頁」），登入你的 ChatGPT（用手機打開也可以），再輸入下面的代碼，15 分鐘內有效。如果網頁說不能用代碼登入，先到 ChatGPT 的「設定 → 安全性」打開裝置代碼登入。";
  LG.done = false; $("loginDevice").classList.add("hidden");
  $("loginLog").textContent = ""; $("loginUrls").innerHTML = ""; $("loginState").textContent = "執行中…"; $("loginState").className = "login-state run";
  $("loginTerm").classList.add("hidden");
  $("loginModal").classList.remove("hidden");
  let r; const run = LG.run;
  try { r = await api("/api/ai-console", { ai: id, mode, relogin }); } catch (e) { if (run !== LG.run) return; LG.done = true; $("loginState").textContent = "無法開始"; $("loginLog").textContent = e.message; $("loginTerm").classList.remove("hidden"); return; }
  if (r.already) {
    if (run === LG.run) { LG.done = true; $("loginState").textContent = "本來就登入著"; $("loginState").className = "login-state ok"; $("loginHint").textContent = "不用再登入，卡片馬上會更新。要換帳號的話，關掉這裡再按「重新登入」。"; }
    return watchLogin(id, true);
  }
  if (run === LG.run) { clearInterval(LG.t); LG.t = setInterval(pollLogin, 800); }
  watchLogin(id);
}
async function pollLogin() {
  if (!LG.id) return;
  const run = LG.run;
  let r; try { r = await api("/api/ai-console/poll", { ai: LG.id, since: LG.since }); } catch { return; }
  if (r.none || run !== LG.run) return;   // 等回應時已經換成另一次登入：舊的結果不要
  if (r.lines?.length) { const log = $("loginLog"); log.textContent += (log.textContent ? "\n" : "") + r.lines.join("\n"); log.scrollTop = log.scrollHeight; LG.since = r.total; }
  const html = (r.code ? `<b class="login-code">${esc(r.code)}</b><button class="btn tiny" data-copy="${esc(r.code)}">複製代碼</button>` : "") + (r.urls || []).filter((u) => u.startsWith("https://")).slice(-3).map((u) => `<button class="btn primary tiny" data-lurl="${esc(u)}" title="${esc(u)}">打開登入網頁</button><small class="dim">${esc(u.length > 70 ? u.slice(0, 70) + "…" : u)}</small>`).join("");
  if (LG.html !== html) $("loginUrls").innerHTML = LG.html = html;   // 沒變就不重畫，按鈕才不會按到一半被換掉
  $("loginUrls").querySelectorAll("[data-copy]").forEach((b) => (b.onclick = () => navigator.clipboard.writeText(b.dataset.copy).then(() => toast("已複製代碼"), () => { })));
  LG.done = r.done; $("loginDevice").classList.toggle("hidden", !(LG.id === "gpt" && r.mode !== "device" && (r.done ? r.rc !== 0 : (r.urls || []).some((u) => u.startsWith("https://auth.openai.com/")))));
  $("loginUrls").querySelectorAll("[data-lurl]").forEach((b) => (b.onclick = () => api("/api/open-login-url", { url: b.dataset.lurl }).catch(() => { })));
  const ready = S.config.ready?.[LG.id];
  if (r.done && (r.rc === 0 || (ready && !LG.wasReady))) { $("loginState").textContent = "已完成"; $("loginState").className = "login-state ok"; clearInterval(LG.t); if (S.loginWatch[LG.id]) watchLogin(LG.id, true); }
  else if (r.done) {
    $("loginState").textContent = "沒有完成，可以再按一次登入"; $("loginState").className = "login-state bad"; clearInterval(LG.t);
    $("loginTerm").classList.remove("hidden");
    if (/no plan found/i.test($("loginLog").textContent)) $("loginHint").textContent = "Google 說這個帳號沒有可用的方案，再按一次登入結果會一樣。請改選個人的 Gmail（公司或學校帳號要管理員開通），並確認帳號滿 18 歲、登記的地區正確。";
  }
}
function sendLoginInput() {
  const v = $("loginInput").value; if (!v || !LG.id) return;
  api("/api/ai-console/input", { ai: LG.id, text: v }).then(() => { $("loginInput").value = ""; }).catch((e) => toast(e.message, true));
}
$("loginSend").onclick = sendLoginInput;
$("loginInput").addEventListener("keydown", (e) => { if (e.key === "Enter") sendLoginInput(); });
$("loginClose").onclick = () => {
  clearInterval(LG.t); $("loginModal").classList.add("hidden");
  if (LG.id && !LG.done) toast("登入還在等你：到瀏覽器完成就好，卡片會自動變成「已就緒」");   // 關視窗不中斷登入
  LG.id = null;
};
$("loginDevice").onclick = () => openLoginWindow("gpt", "device");
$("loginTerm").onclick = async () => {   // 備案：這個 AI 的登入程式一定要真正的終端機
  try { const id = LG.id, r = await api("/api/ai-console", { ai: id, mode: LG.mode, terminal: true }); if (!r.already) toast("已改用終端機視窗，請在那個視窗完成登入"); watchLogin(id, r.already); } catch (e) { toast(e.message, true); }
};
S.loginWatch = {};   // 每個 AI 各等各的：可以連續登入好幾個
function watchLogin(id, now) {   // 安裝 / 登入完成後自動更新卡片狀態，並重新查方案和額度。now：已經登入好了，馬上查，不用等 4 秒
  let n = 0; clearInterval(S.loginWatch[id]); delete S.info[id]; infoUI(id);   // 可能換了帳號：先不顯示舊的
  const tick = async () => {
    if (++n > 240) return clearInterval(mine);
    const st = await api("/api/state").catch(() => null); if (!st) return;
    if (S.loginWatch[id] !== mine) return;   // 等回應時又按了一次登入
    const old = S.config.ready || {}; S.config = st.config; authStatus();
    if (JSON.stringify(old) !== JSON.stringify(st.config.ready)) renderAiCards();   // 狀態有變才重畫，不然正在打的字和打開的選單會被關掉
    // 開始登入時後端已經先登出，所以看到「已登入」就是這次登入的（不能等畫面先變成未登入：瀏覽器自動登入常常不到 4 秒）
    if (st.config.ready?.[id]) { clearInterval(mine); delete S.loginWatch[id]; toast(`✓ ${AIS[id].name} 已連上`); S.infoBusy[id] = false; loadInfo(true, [id]); }
  };
  const mine = S.loginWatch[id] = setInterval(tick, 4000);
  if (now) tick();
}
// =============== 模型偵測 / 剩餘額度 ===============
S.info = {};
S.infoBusy = {};
// 每個 AI 各查各的，先查好的先顯示，不用等最慢的那個
function loadInfo(fresh, ids = Object.keys(AIS)) {
  S.infoAt = Date.now();
  return Promise.all(ids.filter((id) => !S.infoBusy[id]).map(async (id) => {
    S.infoBusy[id] = true;
    if (fresh) document.querySelector(`[data-info="${id}"] .q-refresh`)?.classList.add("spin");
    try { S.info[id] = await api(`/api/ai-info?ai=${id}${fresh ? "&fresh=1" : ""}`); } catch { } finally { S.infoBusy[id] = false; }
    infoUI(id);
  }));
}
// 只換卡片裡「模型 + 額度」那一塊：正在打字的欄位不會被打斷；正在選模型就等下次
function infoUI(id) {
  rsiInfo(id);
  const el = document.querySelector(`[data-info="${id}"]`); if (!el) return;
  if (el.querySelector("select:focus")) return el.querySelector(".q-refresh")?.classList.remove("spin");
  el.innerHTML = S.config.ready?.[id] ? modelSelect(id) + effortSelect(id) + quotaHtml(id) : "";
  el.querySelectorAll("[data-model]").forEach((x) => (x.onchange = () => setModel(id, x.value)));
  el.querySelectorAll("[data-effort]").forEach((x) => (x.onchange = () => setEffort(id, x.value)));
  el.querySelectorAll("[data-refresh]").forEach((x) => (x.onclick = (e) => { e.stopPropagation(); loadInfo(true, [id]); }));
  if (S.infoBusy[id]) el.querySelector(".q-refresh")?.classList.add("spin");
  el.parentElement.querySelectorAll(".ai-cap").forEach((x) => (x.title = x.title.replace(/帳號.*?額度/, `帳號${perOf(id)}額度`)));   // 查到額度才知道是哪個時段
  updateStartHint();
}
const FIVE = "5 小時內", fiveOf = (id) => S.info[id]?.quota?.limits?.find((l) => l.label === FIVE);
const winName = (id) => (fiveOf(id) || (id === "claude" && !S.info[id]?.quota?.limits?.length) ? "5 小時" : "");   // 有 5 小時額度的 AI 看它，不是每週（跟後端 _left_of 一樣）
const perOf = (id) => winName(id) || S.info[id]?.quota?.limits?.reduce((a, b) => (b.left < a.left ? b : a), { left: 101, label: "" }).label || "";   // 上限的 % 是哪個時段的：照查到的，免費版和付費版不一樣
// 最先用完的那個時段剩幾 %（開始前的提醒用）；查不到回傳 undefined
const leftOf = (id) => S.info[id]?.quota?.limits?.length ? Math.min(...S.info[id].quota.limits.map((l) => l.left)) : undefined;
// 討論畫面上方成員列用：「· 剩 93%」（Claude 查不到就不顯示）
function quotaShort(id, d) {
  const left = (d.running ? d.quota?.now?.[id] : undefined) ?? fiveOf(id)?.left ?? leftOf(id);   // 討論中用引擎剛量到的，每次發言前都會更新
  return left === undefined ? "" : ` · <span class="${left > 50 ? "ok-t" : left > 20 ? "mid-t" : "low-t"}">${winName(id)}剩 ${left}%</span>`;
}
function modelSelect(id, cur = S.info[id]?.model || "", pre = "") {   // 主畫面和 RSI 共用：RSI 傳自己選的模型，pre 是 "r"
  const inf = S.info[id];
  if (!inf) return `<div class="ai-meta dim">偵測模型與額度中…</div>`;
  const known = inf.models.some((m) => m.id === cur), def = (inf.models.find((m) => m.default) || {}).name;
  // Gemini 每種思考強度是一個模型：這裡只列一個（強度跟現在一樣的），強度在下面那格選
  const eff = nowModel(id, cur)?.effort || "high", kin = (b) => inf.models.filter((m) => m.base === b);
  const main = (m) => !m.base || m === (kin(m.base).find((x) => x.effort === eff) || kin(m.base).find((x) => x.effort === "high") || kin(m.base)[0]);
  const at = (m) => inf.models.findIndex((x) => x === m || (m.base && x.base === m.base));   // 用同一個模型最強的那種強度排，不會因為選「低」就掉到後面
  const all = inf.models.filter(main).sort((x, y) => at(x) - at(y)), use = all.filter((m) => !m.locked), locked = all.filter((m) => m.locked);   // 後端已照智力排好
  if (use.length < 2 && !locked.length && (!cur || known)) return `<label class="ai-model" title="目前只有這個模型，沒有別的可以選">模型<select disabled><option>${esc(use[0]?.name || "預設")}</option></select>${ic("lock")}</label>`;
  const group = (label, list) => list.length ? `<optgroup label="${label}">${list.map((m) => `<option value="${esc(m.id)}" ${m.id === cur ? "selected" : ""} ${m.locked ? "disabled" : ""} title="${esc(m.desc || "")}">${esc(m.name)}</option>`).join("")}</optgroup>` : "";
  let opts = id === "claude" ? "" : `<option value="" ${cur ? "" : "selected"}>預設${def ? `（${esc(def)}）` : ""}</option>`;
  if (cur && !known) opts += `<option value="${esc(cur)}" selected>${esc(cur)}（自訂）</option>`;
  return `<label class="ai-model">模型<select data-${pre}model="${id}">${opts}${group("可以選（聰明的在上）", use.filter((m) => !m.old))}${group("舊版本", use.filter((m) => m.old))}${group("鎖住：這個帳號不能選", locked)}</select></label>`;
}
// ---- 思考強度：只列這個模型真的能選的 ----
const EFFORTS = { low: "低", medium: "中", high: "高", xhigh: "很高", max: "最高" };
const EFFORT_AUTO = { claude: "high", gpt: "high", gemini: "high", mistral: "low" };   // 跟後端 providers.call 一樣
const nowModel = (id, model = S.info[id].model) => S.info[id].models.find((m) => (model ? m.id === model : m.default));
const effortNote = (e) => (e === "xhigh" || e === "max" ? "。想得久、較耗額度，等待時間會跟著加長" : "");
function effortSelect(id, model = S.info[id]?.model, cur = S.config[id + "_effort"] || "", pre = "") {
  if (!S.info[id] || !S.config.cli?.[id]?.mode) return "";
  const m = nowModel(id, model), pick = (attr, opts) => `<label class="ai-model" title="越高想得越仔細，也越慢、越耗額度">思考<select ${attr}>${opts}</select></label>`;
  const opt = (v, text, on) => `<option value="${esc(v)}" ${on ? "selected" : ""}>${text}</option>`;
  if (m?.base) return pick(`data-${pre}model="${id}"`, Object.keys(EFFORTS).map((e) => S.info[id].models.find((x) => x.base === m.base && x.effort === e)).filter(Boolean).map((x) => opt(x.id, EFFORTS[x.effort], x === m)).join(""));
  const can = m?.efforts || (id === "gemini" && !model ? ["low", "medium", "high"] : []), auto = EFFORT_AUTO[id];
  if (!can.length) return `<label class="ai-model" title="這個模型的思考強度不能選">思考<select disabled><option>固定</option></select>${ic("lock")}</label>`;
  return pick(`data-${pre}effort="${id}"`, opt("", `自動${can.includes(auto) ? `（${EFFORTS[auto]}）` : ""}`, !can.includes(cur)) + can.map((e) => opt(e, EFFORTS[e], e === cur)).join(""));
}
async function setEffort(id, value) {
  try {
    S.config = { ...S.config, ...(await api("/api/settings", { [id + "_effort"]: value })) };
    toast(`✓ ${AIS[id].name} 思考強度：${EFFORTS[value] || "自動"}${effortNote(value)}`);
  } catch (e) { toast(e.message, true); renderAiCards(); }
}
function quotaHtml(id) {
  const q = S.info[id]?.quota; if (!q) return "";
  const plan = q.plan ? `<span class="plan"${q.plan_note ? ` title="${esc(q.plan_note)}"` : ""}>${esc(q.plan)}</span>` : "";
  const refresh = `<button class="q-refresh" data-refresh title="重新查詢額度" aria-label="重新查詢額度">${ic("refresh")}</button>`;
  if (!q.limits?.length) return `<div class="quota qnote">${plan}<span>${esc(plain(q.note))}</span>${q.link ? `<a class="link" role="button" tabindex="0" data-open="${esc(q.link)}">查看</a>` : ""}${refresh}</div>`;
  return q.limits.map((l, i) => {
    const c = l.left > 50 ? "good" : l.left > 20 ? "mid" : "low";
    const rd = l.reset ? new Date(l.reset * 1000) : null, soon = rd && rd - Date.now() < 864e5;   // 一天內顯示時間，否則顯示日期
    const reset = rd ? (soon ? rd.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : `${rd.getMonth() + 1}/${rd.getDate()}`) + " 重置" : "";
    // 每個 AI 都排成一樣：第一行「方案＋剩幾 %」，第二行靠右「重置時間＋重新整理」
    return `<div class="quota"><div class="q-row">${i ? "" : plan}<span>${esc(l.label)}剩 <b class="${c}">${l.left}%</b></span></div>
      <div class="q-reset"><small>${reset}</small>${i ? "" : refresh}</div>
      <div class="q-bar"><i class="${c}" style="width:${l.left}%"></i></div></div>`;
  }).join("") + (q.note ? `<div class="quota qnote"><span>${esc(q.note)}</span></div>` : "");
}
async function setModel(id, value) {
  const key = S.info[id]?.model_key; if (!key) return;
  const m = S.info[id].models.find((x) => (value ? x.id === value : x.default)), eff = S.config[id + "_effort"];
  try {   // 新模型沒有原本選的思考強度：改回自動，不然官方工具會報錯
    S.config = { ...S.config, ...(await api("/api/settings", { [key]: value, ...(eff && !m?.efforts?.includes(eff) ? { [id + "_effort"]: "" } : {}) })) };
    if (S.info[id]) S.info[id].model = value;
    toast(`✓ ${AIS[id].name} 改用 ${value ? m?.name || value : "預設模型"}${m?.effort ? `，思考強度：${EFFORTS[m.effort]}${effortNote(m.effort)}` : ""}`);
    const box = document.querySelector(`[data-info="${id}"]`), at = [...box.querySelectorAll("select")].indexOf(document.activeElement);
    if (at >= 0) document.activeElement.blur();
    infoUI(id); if (at >= 0) box.querySelectorAll("select")[at]?.focus({ preventScroll: true });   // 能選的強度跟著模型變，重畫後鍵盤位置留在原地
  } catch (e) { toast(e.message, true); renderAiCards(); }
}

function renderAiCards() {
  const at = document.activeElement, keep = $("aiCards").contains(at) && ["toggle", "role", "custom"].find((k) => at.dataset[k]), who = keep && at.dataset[keep];
  const roles = S.config.roles || {};
  $("aiCards").innerHTML = Object.entries(AIS).map(([id, a]) => {
    const s = S.sel[id], ready = S.config.ready?.[id];
    return `<div class="ai-card ${id} ${s.on ? "on" : ""}" data-ai="${id}">
      <div class="ai-top"><div class="avatar ${id}">${a.L}</div><b>${a.name}${a.shaky ? ` <span class="shaky" title="常常回得很慢或逾時，討論到一半可能會退出">不穩定</span>` : ""}<small class="${ready ? "dim" : ready === null ? "dim" : "warn-t"}" data-fix="1"${ready === false ? ' role="button" tabindex="0"' : ""}>${ready ? "已就緒" : ready === null ? "檢查中…" : "尚未設定"}</small></b>
        <label class="switch"><input type="checkbox" ${s.on ? "checked" : ""} data-toggle="${id}" aria-label="讓 ${a.name} 參加"><span></span></label></div>
      <select data-talk data-role="${id}" aria-label="${a.name} 的身份">${Object.entries(roles).map(([k, v]) => `<option value="${k}" ${s.role === k ? "selected" : ""}>${esc(v)}</option>`).join("")}<option value="custom" ${s.role === "custom" ? "selected" : ""}>自訂身份…</option></select>
      <input data-talk data-custom="${id}" aria-label="${a.name} 的自訂身份" class="${s.role === "custom" ? "" : "hidden"}" placeholder="例如：重視效能的遊戲引擎專家" value="${esc(s.custom)}">
      <div class="ai-info" data-info="${id}"></div>
      ${s.on ? capInput(id) : ""}
      ${linkBtn(id)}
    </div>`;
  }).join("");
  $("aiCards").querySelectorAll("[data-cap]").forEach((el) => (el.oninput = el.onchange = () => {
    const id = el.dataset.cap, v = +el.value; if (!(v > 0)) return;
    S.sel[id][el.dataset.f] = el.dataset.f.endsWith("ok") ? Math.round(v) : Math.min(100, v);   // pct / tok = 討論，code / codeTok = 寫程式
    P.set("sel", S.sel);
  }));
  Object.keys(AIS).forEach(infoUI);
  const save = () => P.set("sel", S.sel);
  $("aiCards").querySelectorAll(".switch").forEach((el) => (el.onclick = (e) => e.stopPropagation()));   // 不用行內 onclick（內容安全政策會擋）
  $("aiCards").querySelectorAll("[data-toggle]").forEach((el) => (el.onchange = () => { S.sel[el.dataset.toggle].on = el.checked; save(); renderAiCards(); }));
  $("aiCards").querySelectorAll("[data-role]").forEach((el) => (el.onchange = () => { S.sel[el.dataset.role].role = el.value; save(); renderAiCards(); }));
  $("aiCards").querySelectorAll("[data-custom]").forEach((el) => (el.oninput = () => { S.sel[el.dataset.custom].custom = el.value; save(); }));
  $("aiCards").querySelectorAll("[data-link]").forEach((el) => (el.onclick = (e) => { e.stopPropagation(); linkAI(el.dataset.link); }));
  $("aiCards").querySelectorAll("[data-logout]").forEach((el) => (el.onclick = (e) => { e.stopPropagation(); logoutAI(el.dataset.logout, el); }));
  $("aiCards").querySelectorAll("[data-fix]").forEach((el) => (el.onclick = () => { if (el.classList.contains("warn-t")) openSettings(); }));
  if (keep) $("aiCards").querySelector(`[data-${keep}="${who}"]`)?.focus({ preventScroll: true });   // 整排重畫之後，鍵盤的位置要留在原本那一個
  updateStartHint(); modeUI();
}
// 上限方式：% 額度或 Token 數；每個 AI 在自己的卡片上分開分配
const pctMode = () => getRadio("qMode") !== "tokens";
function capOf(id) {   // 這個 AI 目前的上限設定：{pct, tok}
  const s = S.sel[id];
  return { pct: s.pct ?? 10, tok: s.tok ?? S.config.token_budget ?? 60000 };
}
function capUsesPct(id) { return pctMode() && (S.config.pct_ais || Object.keys(AIS)).includes(id) && S.config.cli?.[id]?.mode !== false && (id === "claude" || S.config.cli?.[id]?.mode); }
// 寫程式的上限也是每個 AI 各自設定（開始寫程式前還能再調整）
const codeCapOf = (id) => ({ pct: S.sel[id]?.code ?? 10, tok: S.sel[id]?.codeTok ?? S.config.code_budget ?? 250000 });
function capInput(id) {
  const pct = capUsesPct(id), u = pct ? "pct" : "tok", what = pct ? `最多用掉這個 AI 帳號${perOf(id)}額度的幾 %` : "最多讓這個 AI 用多少 token";
  return [["討論上限", pct ? "pct" : "tok", capOf(id)[u], `一場討論${what}`, 300000], [{ talk: "寫程式、文件上限", code: "寫程式上限", doc: "做文件上限" }[getRadio("mode")] || "畫圖上限", pct ? "code" : "codeTok", codeCapOf(id)[u], `${{ talk: "一次寫程式或做文件", code: "一次寫程式", doc: "一次做文件" }[getRadio("mode")] || "一次畫圖"}（包含${isDraw() ? "投票" : "審查"}）${what}`, 1000000]].map(([t, f, v, tip, max]) =>
    `<label class="ai-cap" ${t === "討論上限" ? "data-talk" : ""} title="${tip}">${t}
    <input data-cap="${id}" data-f="${f}" type="number" min="${pct ? 1 : 5000}" max="${pct ? 100 : max}" step="${pct ? 1 : 5000}" value="${v}"><span>${pct ? "%" : "tokens"}</span></label>`).join("");
}
document.querySelectorAll("input[name=qMode]").forEach((r) => (r.onchange = () => { P.set("qMode", getRadio("qMode")); renderAiCards(); autoUI(); }));
// ---- 到上限自動續加 ----
S.auto = { on: false, pct: 5, tok: 30000, max: 5 };   // 開 App 時由 applyPrefs 換成記住的設定
function autoUI() {
  const pct = pctMode();
  $("optAuto").checked = S.auto.on; $("autoWrap").classList.toggle("hidden", !S.auto.on);
  $("optAutoAmt").value = pct ? S.auto.pct : S.auto.tok; $("optAutoAmt").step = pct ? 1 : 5000;
  $("optAutoUnit").textContent = pct ? "%" : " tokens"; $("optAutoMax").value = S.auto.max;
}
const saveAuto = () => P.set("auto", S.auto);
$("optAuto").onchange = () => { S.auto.on = $("optAuto").checked; saveAuto(); autoUI(); };
$("optAutoAmt").oninput = $("optAutoAmt").onchange = () => { const v = +$("optAutoAmt").value; if (v > 0) { if (pctMode()) S.auto.pct = v; else S.auto.tok = Math.round(v); saveAuto(); } };
$("optAutoMax").oninput = $("optAutoMax").onchange = () => { const v = +$("optAutoMax").value; if (v >= 1) { S.auto.max = Math.min(20, Math.round(v)); saveAuto(); } };
// ---- 直接製作：要做什麼已經很清楚時，跳過討論 ----
const MODES = {
  talk: { name: "先討論", rules: "只用在討論。寫程式、做文件各有自己的規則，切換上面的模式就能設定。", ai: "至少選 2 個，可以各自指定身份（只在討論時用）", flow: ["你提問", "AI 分析", "問你細節", "AI 討論", "給出答案", "一起寫程式"], hint: "想要一張圖也直接說，AI 會自己判斷，討論完就畫", ph: "例如：幫我的專案加上使用者登入功能，應該怎麼設計？（可以按左邊的加號，或直接把檔案拖進來）" },
  code: { name: "寫程式", rules: "只用在寫程式和審查，討論完再寫程式也會用這一份。", ai: "至少選 1 個；選 2 個以上，其他 AI 才會幫忙審查", flow: ["你說要做什麼", "一個 AI 寫", "自動檢查語法", "其他 AI 審查", "修到好"], hint: "適合小程式，或已經討論過、要重做的", ph: "寫清楚：要做什麼、一定要有哪些功能、用什麼語言、怎樣算完成。\n例如：用一個 HTML 檔做記帳小工具，可以新增、刪除、按月份看總額，資料存在瀏覽器裡。" },
  doc: { name: "做文件", rules: "只用在做簡報、Word、Excel，討論完再做文件也會用這一份。", ai: "至少選 1 個；選 2 個以上，其他 AI 才會幫忙審稿", flow: ["你說要做什麼", "AI 分工製作", "其他 AI 審稿", "改好存檔"], hint: "內容已經有了，或主題很明確時用", ph: "寫清楚：主題、給誰看、一定要有哪些內容。要幾頁在下面填。可以附上資料或以前的討論。\n例如：把附加的會議紀錄做成簡報，給主管看，重點放在進度和需要決定的事。" },
  draw: { name: "直接繪圖", base: "doc", rules: "畫圖跟做文件用同一份規則。", ai: "選幾個就畫幾張；選 2 個以上會投票選最好的，選愈多用的額度愈多", flow: ["你描述要的圖", "每個 AI 各畫一張", "不看是誰畫的，投票", "平手就給你選", "你說哪裡要改"], hint: "AI 畫的是插畫，不是照片", ph: "寫清楚：畫什麼、什麼風格和顏色、要不要有字、橫的還是直的。\n例如：一隻橘貓坐在窗邊看雨，橫的，柔和的水彩色調，不要有字。" },
};
const baseMode = () => MODES[getRadio("mode")].base || getRadio("mode");   // 規則和額度沿用哪一種
const isDraw = () => getRadio("mode") === "draw";
S.dir = { kinds: { pptx: true }, pages: {}, roles: {}, rounds: { code: 2, doc: 1 } };
const DOC_KINDS = { pptx: "簡報（PPT）", docx: "Word", xlsx: "Excel" };
const kindsOn = () => Object.keys(DOC_KINDS).filter((k) => S.dir.kinds[k]);
const jobsOf = (kinds) => Object.keys(DOC_JOBS).filter((j) => (j === "sheet" ? kinds.includes("xlsx") : j === "layout" ? kinds.includes("pptx") : kinds.some((k) => k !== "xlsx")));
// 分工：每份工作最多兩個 AI 一起做，不選就由 App 自動分配。主畫面和討論完的卡片共用（S.dir.roles）
function jobPicks(box, kinds, on) {
  const roles = S.dir.roles, name = (a) => (AIS[a] || LEGACY[a] || { name: a }).name;
  box.innerHTML = jobsOf(kinds).map((j) => {
    const cur = (roles[j] = (roles[j] || []).filter((a) => on.includes(a)));
    const sel = (i, none, list) => `<select data-job="${j}" data-i="${i}" aria-label="${DOC_JOBS[j]}${i ? "的第二個 AI" : ""}"><option value="">${none}</option>${list.map((a) => `<option value="${a}" ${a === cur[i] ? "selected" : ""}>${esc(name(a))}</option>`).join("")}</select>`;
    return `<label class="pick">${DOC_JOBS[j]} ${sel(0, "自動分配", on)}</label>${cur[0] && j !== "sheet" && on.length > 1 ? sel(1, "＋ 再加一個", on.filter((a) => a !== cur[0])) : ""}`;
  }).join("");
  box.querySelectorAll("[data-job]").forEach((el) => (el.onchange = () => {
    const cur = roles[el.dataset.job].slice(); cur[+el.dataset.i] = el.value;
    roles[el.dataset.job] = [...new Set(cur.filter(Boolean))]; jobPicks(box, kinds, on);
  }));
}
// 要做幾頁：留空由 AI 決定。主畫面和討論完的卡片共用（S.dir.pages）
const pageInputs = (kinds) => [["pptx", "簡報幾張", "張（含封面）", 2], ["docx", "Word 幾頁", "頁（大約）", 1]].filter(([k]) => kinds.includes(k)).map(([k, t, u, min]) =>
  `<label class="og-num pg-num">${t} <input type="number" data-pages="${k}" min="${min}" max="60" placeholder="AI 決定" title="${min}～60，留空由 AI 決定" value="${S.dir.pages[k] || ""}"> ${u}</label>`).join("");
const bindPages = () => document.querySelectorAll("[data-pages]").forEach((el) => (el.onchange = () => (el.value = S.dir.pages[el.dataset.pages] = +el.value ? Math.min(60, Math.max(+el.min, Math.round(+el.value))) : "")));
function modeUI() {
  const m = getRadio("mode"), M = MODES[m], D = S.dir, on = Object.keys(AIS).filter((a) => S.sel[a].on), box = $("directOpts");
  document.body.classList.toggle("direct", baseMode() !== "talk"); box.classList.toggle("hidden", m === "talk" || m === "draw");
  $("aiHint").textContent = M.ai; rulesUI();
  $("flow").innerHTML = M.flow.map((t) => `<span>${t}</span>`).join(""); $("modeHint").textContent = M.hint; $("topic").placeholder = M.ph;
  if (m === "talk" || m === "draw") return;
  const pick = (key, title, cur) => `<label class="pick">${title} <select data-who="${key}">${on.map((a) => `<option value="${a}" ${a === cur ? "selected" : ""}>${AIS[a].name}</option>`).join("")}</select></label>`;
  const rounds = on.length < 2 ? "" : `<label class="og-num">${m === "code" ? "審查" : "審稿"}最多 <input type="number" id="dirRounds" min="${m === "code" ? 1 : 0}" max="4" value="${D.rounds[m]}"> 輪<span class="og-hint">上限 4 輪${m === "code" ? "" : "，0 = 不審稿"}</span></label>`;
  box.innerHTML = `<span class="og-label">${M.name}</span>` + (m === "code"
    ? `<button class="btn ghost tiny" id="dirFolder" type="button">${ic("folder")}${S.folder ? "更換" : "選擇"}資料夾</button><span class="og-hint">${esc(S.folder || "還沒選（可以選空資料夾）")}</span>${on.length ? pick("writer", "誰來寫", (D.writer = on.includes(D.writer) ? D.writer : on.includes("claude") ? "claude" : on[0])) : ""}${rounds}`
    : Object.entries(DOC_KINDS).map(([k, t]) => `<label class="switch"><input type="checkbox" data-kind-on="${k}" ${D.kinds[k] ? "checked" : ""}><span></span>${t}</label>`).join("") + pageInputs(kindsOn()) + rounds + `<div class="picks" id="dirPicks"></div>`);
  bindPages();
  if (m === "doc" && on.length) jobPicks($("dirPicks"), kindsOn(), on);
  box.querySelectorAll("[data-who]").forEach((el) => (el.onchange = () => (D.writer = el.value)));
  box.querySelectorAll("[data-kind-on]").forEach((el) => (el.onchange = () => { D.kinds[el.dataset.kindOn] = el.checked; modeUI(); }));
  if ($("dirRounds")) $("dirRounds").onchange = () => (D.rounds[m] = +$("dirRounds").value);
  if ($("dirFolder")) $("dirFolder").onclick = async () => { const f = await pickFolder().catch((e) => toast(e.message, true)); if (f) { S.folder = f; renderAttach(); } };
}
document.querySelectorAll("input[name=mode]").forEach((r) => (r.onchange = renderAiCards));
const makeCaps = (ais) => Object.fromEntries(ais.map((a) => { const u = capUsesPct(a) ? "pct" : "tok"; return [a, { [u]: codeCapOf(a)[u] }]; }));
// 送出用的設定；還缺東西就說明並回傳 null，先討論就回傳 undefined
function directOpts(ais) {
  const kind = getRadio("mode"), D = S.dir;
  if (baseMode() === "talk") return undefined;
  if (kind === "code" && !S.folder) return toast("請先選擇要寫進哪個資料夾", true), null;
  if (kind === "doc" && !kindsOn().length) return toast("請至少選一種：簡報、Word 或 Excel", true), null;
  if (kind === "code" && !confirm(`不討論，直接開始寫。AI 會修改這個資料夾中的檔案：\n${S.folder}\n\n（會先自動備份，可一鍵還原）確定開始？`)) return null;
  const caps = makeCaps(ais);
  if (kind === "draw") return { kind: "doc", kinds: ["draw"], rounds: 1, caps };
  return { kind, writer: D.writer, kinds: kindsOn(), roles: D.roles, rounds: D.rounds[kind], pages: D.pages, caps };
}
// 在「開始」按鈕下方直接說明為什麼還不能開始
function updateStartHint() {
  const on = Object.entries(S.sel).filter(([, s]) => s.on).map(([a]) => a);
  const notReady = on.filter((a) => !S.config.ready?.[a]).map((a) => AIS[a].name);
  let msg = "";
  const least = baseMode() === "talk" ? 2 : 1;
  if (on.length < least) msg = `請至少開啟 ${least} 個 AI（點卡片右上角的開關）`;
  else if (notReady.length) msg = `${notReady.join("、")} 還沒登入，請按該 AI 卡片上的「登入」按鈕（或 <a class="link" role="button" tabindex="0" id="hintSettings">前往設定</a>），或關掉該 AI 改選其他 AI`;
  // 額度快用完：開始後很快就會退出，先講清楚（只提醒，不擋，因為可能剛好重置）
  const low = on.filter((a) => leftOf(a) <= 2);
  S.usable = on.length - low.length;
  $("startHint").innerHTML = msg || (low.length ? `${low.map((a) => `${AIS[a].name} 只剩 ${leftOf(a)}%`).join("、")}，開始後很快就會退出，建議先關掉` : on.length < 2 && !isDraw() ? `只選一個 AI：做完後沒有別人${getRadio("mode") === "doc" ? "審稿" : "審查"}，請自己檢查成品` : "");
  $("startHint").classList.toggle("hidden", !$("startHint").innerHTML);
  $("startBtn").classList.toggle("dim-btn", !!msg);
  const l = $("hintSettings"); if (l) l.onclick = openSettings;
  return !msg;
}

// =============== 歷史 ===============
const STATUS = { running: "進行中", waiting: "等你回答", consensus: "已共識", limit: "達上限", deadlock: "僵局收斂", plateau: "沒有新進展", stopped: "已停止", error: "錯誤", direct: "直接製作" };
// RSI 自己開的討論：題目是給 AI 看的一大段指示，畫面只顯示這是哪一輪、在修什麼
function shortTopic(t) {
  if (/^下面是使用者之前一場討論的結論，列了「AI ?協作(?:討論室|競技場)」/.test(t)) return "RSI 清點：哪些修好了、哪些還沒";
  if (!/^你們要改進的是「AI ?協作(?:討論室|競技場)」/.test(t)) return t;
  return `RSI 第 ${(t.match(/第 (\d+\/\d+) 輪/) || [])[1] || "?"} 輪：${(t.match(/只處理下面這一項[^\n]*\n「([^\n]{1,80})/) || [, "AI 自己找問題"])[1].replace(/」$/, "")}`;
}
async function loadHistory() {
  const list = await api("/api/debates").catch(() => null);
  if (!list) return;   // 暫時讀不到：留著原本的清單，變成空的會像紀錄被刪光
  const at = list.find((d) => d.id === S.current)?.at; if (at !== S.histAt) { S.histAt = at; S.tickAt = 0; tick(); }   // 開著的這場在另一台（電腦或手機）有新進度：馬上重讀，不等 60 秒
  for (const d of list) delete d.at;
  const same = JSON.stringify([list, S.current]); if (same === S.hist) return; S.hist = same;   // 沒變就不重畫，正在點的那一筆才不會被換掉
  $("history").innerHTML = list.length ? "" : `<div class="hint small" style="padding:8px">還沒有紀錄</div>`;
  const old = list.filter((d) => d.archived).length, box = document.createElement("details");
  box.className = "h-old"; box.open = !!S.oldOpen; box.innerHTML = `<summary>已封存 ${old} 筆</summary>`;
  box.ontoggle = () => { S.oldOpen = box.open; };
  for (const d of list) {
    const el = document.createElement("div");
    el.className = "h-item" + (S.current === d.id ? " active" : "");
    el.innerHTML = `<div class="t">${esc(shortTopic(d.topic))}</div><div class="s"><span class="badge b-${d.status}">${STATUS[d.status] || d.status}</span> ${new Date(d.created * 1000).toLocaleString()}</div><button class="del" title="刪除" aria-label="刪除這筆紀錄">${ic("x")}</button>`;
    el.onclick = async () => {
      if (d.archived) {
        if (!confirm("取消封存這筆紀錄？\n\n會移到清單最上面並打開。清單只留 10 筆，最舊的一筆會換成封存。")) return;
        try { await api(`/api/debate/${d.id}/unarchive`, {}); } catch (e) { return toast(e.message, true); }
      }
      nav(false); openSession(d.id);
    };
    el.tabIndex = 0; el.onkeydown = (e) => { if (e.key === "Enter" && e.target === el) el.click(); };
    if (!REMOTE()) el.title = d.archived ? "已封存：點一下可以取消封存，按右鍵下載" : "按右鍵下載";
    el.oncontextmenu = (ev) => { ev.preventDefault(); if (!REMOTE()) downloadDebate(d); };
    el.querySelector(".del").onclick = async (ev) => { ev.stopPropagation(); if (!confirm("刪除這筆紀錄？（不會影響專案檔案）")) return; try { await api(`/api/debate/${d.id}/delete`, {}); } catch (e) { return toast(e.message, true); } if (S.current === d.id) showComposer(); loadHistory(); };
    (d.archived ? box : $("history")).appendChild(el);
  }
  if (old) $("history").appendChild(box);
}

// 下載成檔案，到另一台電腦按「匯入討論」就能看、能接著討論
async function downloadDebate(d) {
  try {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(await api(`/api/debate/${d.id}/export`, {}))], { type: "application/json" }));
    a.download = `AI討論_${d.topic.slice(0, 30).replace(/[\\/:*?"<>|\s.]+/g, " ").trim() || d.id}.json`;
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    toast("已下載。裡面有你附加的檔案內容，傳給別人前請留意");
  } catch (e) { toast(e.message, true); }
}
$("importBtn").onclick = async () => {
  $("importBtn").disabled = true;
  try {
    const r = await api("/api/import", {});
    if (r.added || r.same || r.bad.length) toast([r.added && `已匯入 ${r.added} 場`, r.same && `${r.same} 場已經有了`, ...r.bad].filter(Boolean).join("；"), !!r.bad.length);
    if (r.added) loadHistory();
  } catch (e) { toast(e.message, true); } finally { $("importBtn").disabled = false; }
};

// =============== 新問題 ===============
function showComposer() { S.current = null; clearInterval(S.poll); $("arena").classList.add("hidden"); $("composer").classList.remove("hidden"); loadHistory(); }
$("newBtn").onclick = () => { nav(false); showComposer(); };
async function pickFolder() {
  if (!REMOTE()) return (await api("/api/pick-folder", {})).folder;
  await refreshConfig(); const list = S.config.folders || [];
  if (!list.length) { toast("電腦上還沒有用過的專案資料夾，請先在電腦上用一次", true); return ""; }
  return new Promise((ok) => {   // 手機：從電腦上用過的資料夾裡選
    const el = document.createElement("div"); el.className = "modal"; el.setAttribute("role", "dialog"); el.setAttribute("aria-label", "選擇專案資料夾");
    el.innerHTML = `<div class="modal-card surface"><h3>選擇專案資料夾</h3><p class="hint">只列出電腦上用過的</p><div class="pick-list">${list.map((p, i) => `<button type="button" class="btn ghost wide" data-i="${i}">${ic("folder")}<span>${esc(baseName(p))}<small>${esc(p)}</small></span></button>`).join("")}</div><div class="row end"><button class="btn ghost" type="button" data-close>取消</button></div></div>`;
    el.onclick = (e) => { const b = e.target.closest("[data-i]"); if (b || e.target === el || e.target.closest("[data-close]")) { el.remove(); ok(b ? list[+b.dataset.i] : ""); } };
    document.body.appendChild(el); el.querySelector("button").focus();
  });
}

// ---- 附件（Discord 式）----
S.files = [];
const MAX_FILES = 30, MAX_DROP = 2 * 1024 * 1024;
const fsize = (n) => (n >= 1048576 ? (n / 1048576).toFixed(1) + " MB" : n >= 1024 ? (n / 1024).toFixed(1) + " KB" : n + " B");
const baseName = (p) => p.split(/[\\/]/).filter(Boolean).pop() || p;
function attHtml(f, i) {
  const ext = (f.debate ? [, "重點"] : f.name.match(/\.([^.]+)$/) || [, "檔"])[1].slice(0, 4).toUpperCase();
  return `<div class="att" title="${esc(f.path || f.name)}"><div class="att-ic file">${esc(ext)}</div><div class="att-meta"><b>${esc(f.name)}</b><small>${f.debate ? "只給 AI 看重點" : fsize(f.size || 0)}</small></div><button type="button" class="att-x" data-rm="${i}" title="移除" aria-label="移除">${ic("x")}</button></div>`;
}
// 三個可以附加東西的地方：新問題（MAIN）、途中補充（S.say）、卡片（S.card：回答 AI 的問題、修正意見）
const MAIN = { el: "attachList", get files() { return S.files; }, get folder() { return S.folder; }, set folder(v) { S.folder = v; } };
const newSpot = (el) => ({ el, files: [], folder: "" });
const asRef = (t) => t !== MAIN && !!(S.data?.folder || S.data?.code);   // 這場已經有專案：再加的資料夾只給 AI 參考
S.say = newSpot("sayFiles"); S.card = newSpot("cardFiles");
const renderAttach = () => renderSpot(MAIN);
function renderSpot(t) {
  const el = $(t.el); if (!el || ![MAIN, S.say, S.card].includes(t)) return;   // 等待選檔時已經換到另一場
  const self = t === MAIN && isSelfFolder();
  el.innerHTML = (t.folder ? `<div class="att folder${self ? " self" : ""}" title="${esc(t.folder)}"><div class="att-ic">${ic(self ? "code" : "folder")}</div><div class="att-meta"><b>${esc(self ? "App 本身的程式碼" : baseName(t.folder))}</b><small>${self ? "開發者模式：AI 會修改這個 App" : asRef(t) ? "參考資料夾：AI 只看不改" : "專案資料夾"}</small></div><button type="button" class="att-x" data-rm="folder" title="移除" aria-label="移除">${ic("x")}</button></div>` : "") + t.files.map(attHtml).join("");
  el.classList.toggle("hidden", !el.childElementCount);
  el.querySelectorAll("[data-rm]").forEach((b) => (b.onclick = () => { if (b.dataset.rm === "folder") t.folder = ""; else t.files.splice(+b.dataset.rm, 1); renderSpot(t); }));
  if (t === MAIN) modeUI();   // 直接寫程式用的是同一個資料夾
}
function addFiles(list, t = MAIN) {
  for (const f of list) {
    if (t.files.length >= MAX_FILES) { toast(`最多附加 ${MAX_FILES} 個檔案`, true); break; }
    if (t.files.some((x) => (x.path && x.path === f.path) || (!x.path && x.name === f.name && x.content === f.content && x.debate === f.debate))) continue;
    t.files.push(f);
  }
  renderSpot(t);
}
const cardPlus = () => `<div class="attach-wrap"><button type="button" class="btn ghost" id="cardPlus">${ic("plus")}附加檔案或資料夾</button></div>`;
const sendable = (fs) => fs.map((f) => (f.path ? { name: f.name, path: f.path } : f.debate ? { name: f.name, debate: f.debate } : { name: f.name, content: f.content }));
// 只有一份選單，按哪個「＋」就移到哪裡
const menu = $("attachMenu"), oldList = $("oldList"); let menuBtn = $("plusBtn"), menuFor = MAIN;
const closeMenu = () => { menu.classList.add("hidden"); menuBtn.classList.remove("open"); };
function openMenu(b, t) {
  const again = b === menuBtn && !menu.classList.contains("hidden"); closeMenu(); if (again) return;
  menuBtn = b; menuFor = t; b.after(menu); oldList.classList.add("hidden");
  menu.querySelector('[data-pick="folder"] div').innerHTML = asRef(t) ? "<b>附加參考資料夾</b><small>AI 只會看，不會改裡面的檔案</small>" : "<b>附加專案資料夾</b><small>AI 會看整個專案，之後可以寫程式或做文件</small>";
  const r = b.getBoundingClientRect(), below = innerHeight - r.bottom; menu.classList.toggle("up", below < 440 && r.top > below);
  menu.classList.remove("hidden"); b.classList.add("open");
}
$("plusBtn").onclick = () => openMenu($("plusBtn"), MAIN); $("sayPlus").onclick = () => openMenu($("sayPlus"), S.say);
document.addEventListener("click", (e) => { if (!e.target.closest(".attach-wrap")) closeMenu(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeMenu(); });
// 以前的討論：最新 10 筆有結果的，點一筆加一筆，也可以全部加入
async function oldDebates() {
  const box = oldList, t = menuFor, list = (await api("/api/debates")).filter((d) => !["running", "waiting", "error"].includes(d.status) && (t === MAIN || d.id !== S.current)).slice(0, 10);
  const item = (d) => ({ name: shortTopic(d.topic).slice(0, 60), debate: d.id });
  box.innerHTML = list.length ? `<button type="button" class="all">全部加入（${list.length} 筆）</button>` + list.map((d, i) => `<button type="button" data-i="${i}" title="${esc(shortTopic(d.topic).slice(0, 300))}">${esc(shortTopic(d.topic).slice(0, 60))}</button>`).join("") : `<div class="hint small" style="padding:8px 12px">還沒有可以用的討論</div>`;
  box.querySelectorAll("button").forEach((b) => (b.onclick = () => { addFiles(b.dataset.i ? [item(list[+b.dataset.i])] : list.map(item), t); closeMenu(); }));
}
menu.querySelectorAll("[data-pick]").forEach((b) => (b.onclick = async () => {
  if (b.dataset.pick === "debate") {
    if (!oldList.classList.toggle("hidden")) oldDebates().catch((e) => toast(e.message, true));
    return;
  }
  const t = menuFor; closeMenu();
  try {
    if (b.dataset.pick === "files" && REMOTE()) { const el = $("phoneFiles"); el.value = ""; el.onchange = () => readFiles([...el.files], t); el.click(); }
    else if (b.dataset.pick === "folder") { const f = await pickFolder(); if (f) { t.folder = f; renderSpot(t); } }
    else { const r = await api("/api/pick-files", {}); addFiles(r.files || [], t); }
  } catch (e) { toast(e.message, true); }
}));
// 拖曳檔案進輸入框。編碼判斷跟後端的 decode() 一樣：舊的中文檔是 Big5
function decodeText(buf) {
  const b = new Uint8Array(buf);
  if (b[0] === 0xff && b[1] === 0xfe) return new TextDecoder("utf-16le").decode(b);
  if (b[0] === 0xfe && b[1] === 0xff) return new TextDecoder("utf-16be").decode(b);
  if (b.subarray(0, 4096).includes(0) || String.fromCharCode(...b.subarray(0, 5)) === "%PDF-") return null;
  for (const enc of ["utf-8", "big5"]) try { return new TextDecoder(enc, { fatal: true }).decode(b); } catch { }
  return new TextDecoder().decode(b);
}
const box = $("composeBox"); let dragDepth = 0;
box.addEventListener("dragenter", (e) => { if (e.dataTransfer?.types?.includes("Files")) { e.preventDefault(); dragDepth++; box.classList.add("drag"); } });
box.addEventListener("dragover", (e) => { if (e.dataTransfer?.types?.includes("Files")) e.preventDefault(); });
box.addEventListener("dragleave", () => { if (--dragDepth <= 0) { dragDepth = 0; box.classList.remove("drag"); } });
const onDrop = (to) => (e) => {
  e.preventDefault(); dragDepth = 0; box.classList.remove("drag");
  return readFiles([...e.dataTransfer.files], to());   // 等待轉檔時，瀏覽器會把 dataTransfer 清空，使用者也可能換到另一場
};
async function readFiles(list, dest) {
  const got = [], skipped = [];
  S.reading = (S.reading || 0) + 1;
  for (const f of list) {
    const office = /\.(docx|docm|xlsx|xlsm|pptx|pptm)$/i.test(f.name);
    if (f.size > (office ? 10 * 1024 * 1024 : MAX_DROP)) { skipped.push(f.name + (REMOTE() ? "（太大，請改在電腦上附加）" : "（太大，請改按加號選檔案）")); continue; }
    if (office) {
      try {
        const url = await new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = no; r.readAsDataURL(f); });
        got.push({ name: f.name, size: f.size, content: (await api("/api/convert", { name: f.name, data: url.split(",")[1] || "" })).content });
      } catch (e) { skipped.push(`${f.name}（${e.message || "讀不到"}）`); }
      continue;
    }
    const text = await f.arrayBuffer().then(decodeText).catch(() => null);
    if (text == null) { skipped.push(f.name + "（不是文字檔）"); continue; }
    got.push({ name: f.name, size: f.size, content: text });
  }
  S.reading--; addFiles(got, dest);
  if (skipped.length) toast("已略過：" + skipped.join("、"), true);
}
box.addEventListener("drop", onDrop(() => MAIN)); $("sayBar").addEventListener("drop", onDrop(() => S.say));
window.addEventListener("dragover", (e) => e.preventDefault());   // 拖到輸入框以外的地方時，不要讓瀏覽器直接開啟檔案
window.addEventListener("drop", (e) => e.preventDefault());
$("startBtn").onclick = async () => {
  const topic = $("topic").value.trim();
  if (!topic) return toast(isDraw() ? "請先寫你想要什麼圖" : baseMode() === "talk" ? "請先輸入你的問題" : "請先寫清楚要做什麼");
  if (S.reading) return toast("檔案還在讀取，請稍等一下再按", true);
  const participants = Object.entries(S.sel).filter(([, s]) => s.on).map(([ai, s]) => ({ ai, role: s.role, custom: s.custom, cap_pct: capOf(ai).pct, cap_tok: capOf(ai).tok }));
  if (!updateStartHint()) return toast($("startHint").textContent, true);
  const least = Math.min(2, participants.length);
  if (S.usable < least && !confirm(`${$("startHint").textContent}。\n\n額度夠的 AI 不到 ${least} 個，很可能一開始就停下來。還是要開始？`)) return;
  const direct = directOpts(participants.map((p) => p.ai)); if (direct === null) return;
  $("startBtn").disabled = true;
  try {
    const files = sendable(S.files);
    const send = (reload) => askReuse((reuse) => api("/api/debate", { reuse, topic, direct, draw_caps: makeCaps(participants.map((p) => p.ai)), reload, folder: S.folder, files, participants, clarify: $("optClarify").checked, max_rounds: +$("optRounds").value, quota_mode: getRadio("qMode"), auto_extend: S.auto, web: $("optWeb").checked, web_engine: getRadio("webEng") || "builtin", endless: $("optEndless").checked, drop_on_limit: $("optDrop").checked }));
    const r = await send(false).catch((e) => {
      if (e.code !== "mismatch") throw e;
      if (!confirm(`${e.message}\n\n按「確定」改用資料夾裡目前的版本；按「取消」先不開始。`)) return null;
      return send(true);
    });
    if (!r) return;
    $("topic").value = ""; S.files = []; S.folder = ""; renderAttach(); openSession(r.id);
  } catch (e) { toast(e.message, true); } finally { $("startBtn").disabled = false; }
};
$("topic").addEventListener("keydown", (e) => { if (e.key === "Enter" && e.ctrlKey) $("startBtn").click(); });

// =============== 進行中畫面 ===============
async function openSession(id) {
  if (S.data?.id !== id) S.data = null;   // 新的還沒讀到：上面的按鈕先不能按，不然會照上一場的狀態動到這一場
  S.current = id; S.answers = {}; S.card = newSpot("cardFiles"); S.sig = ""; S.lastErr = ""; S.tickAt = 0; clearInterval(S.poll);
  $("composer").classList.add("hidden"); $("arena").classList.remove("hidden"); $("feed").innerHTML = "";
  loadHistory();
  await tick();
  if (S.current !== id) return;   // 等待時又點了另一場：不要多開一個停不掉的計時器
  clearInterval(S.poll); S.poll = setInterval(tick, REMOTE() ? 3000 : 1500);
}
const mmss = (s) => `${s < 3600 ? Math.floor(s / 60) : `${Math.floor(s / 3600)}:${String(Math.floor(s / 60) % 60).padStart(2, "0")}`}:${String(s % 60).padStart(2, "0")}`;
// 已經多久、這一步最多再等多久。AI 看檔案或補答案時會分好幾步，每一步重新倒數
const waiting = (d) => !d.running && d.stage === "awaiting_user" && d.status !== "error";   // 等使用者回答：一樣可以暫停和停止
// 對時：電腦的時間 - 這台裝置的時間。來回越快的那次越準；差超過誤差範圍，代表有人改過時鐘，重新對
function syncClock(clock, t0, t1 = Date.now() / 1000) {
  const off = clock - (t0 + t1) / 2, err = (t1 - t0) / 2, c = S.sync;
  if (clock && (!c || err <= c.err || Math.abs(off - c.off) > err + c.err + 1)) S.sync = { off, err };
}
function drawClock(d) {
  let now = Date.now() / 1000 + (S.sync?.off || 0);
  if (d.running && d.phase_at) now = d.phase_at + Math.max(0, Math.floor(now - d.phase_at));   // 三個時間在同一秒一起跳
  const secs = d.running && d.phase_at ? Math.round(now - d.phase_at) : 0;
  const rest = (d.phase_ai || "").split(",").map((k) => [AIS[k]?.name || k, Math.round((d.until?.[k] || 0) - now), d.step_max?.[k] ? `（共 ${mmss(d.step_max[k])}）` : ""]).filter(([, s]) => s > 0);
  const all = rest.map(([, s]) => s), same = Math.max(...all) - Math.min(...all) < 3 && (all.length > 1 || d.phase.includes(rest[0]?.[0]));   // 只剩一個、前面又沒寫是誰：寫出名字
  const one = rest.every((x) => x[2] === rest[0][2]);   // 總時間都一樣：最後寫一次就好
  const left = !rest.length ? "" : `，這一步最多再等 ${one && same ? mmss(Math.max(...all)) : rest.map(([n, s, t]) => `${n} ${mmss(s)}${one ? "" : t}`).join("、")}${one ? rest[0][2] : ""}`;
  const busy = (d.phase_ai || "").split(",").filter((k) => d.until?.[k] > 0).map((k) => AIS[k]?.name || k);   // 超過預計時間也還在做，不能說已經停了
  const ran = d.ran ? Math.round(d.ran[0] + (d.running && d.ran[1] ? now - d.ran[1] : 0)) : 0;
  const text = (d.running && d.paused ? (busy.length ? `準備暫停：等 ${busy.join("、")} 做完手上這一步才會停${left}。要馬上停請按「停止」` : "已暫停，現在不會用到額度。按「繼續」會從這裡接著跑") : d.running ? d.phase + (secs ? `　已經 ${mmss(secs)}${left}` : "") : waiting(d) ? (d.paused ? "已暫停。可以先回答，按「繼續」後 AI 才會開始" : "等你回答") : d.phase) + (ran ? `　整個案子${d.running ? "已" : "共"}執行 ${mmss(ran)}` : "");
  if ($("phase").textContent !== text) $("phase").textContent = text;
  S.clock = secs ? mmss(secs) : ""; const live = $("liveCode"); if (live) live.querySelector(".lc-clock").textContent = S.clock;
}
setInterval(() => { if (S.data?.running && S.data.id === S.current && !S.offline && !document.hidden) drawClock(S.data); }, 250);   // 一秒看四次：手機忙的時候才不會漏掉一秒、一次跳兩秒
async function tick() {
  const id = S.current; if (!id || S.ticking) return;   // 上一次還沒回來就不再送
  // 視窗縮小時、或討論已經結束時，不用每 1.5 秒拿一次整份紀錄
  if (S.data?.id === id && (document.hidden || !S.data.running) && Date.now() - (S.tickAt || 0) < (S.data.running ? 6000 : S.data.quota?.settled === false ? 5000 : 60000)) return;   // 結束後只剩補量會變；按任何按鈕都會立刻重讀
  S.tickAt = Date.now(); S.ticking = true; const t0 = S.tickAt / 1000;
  try {
    let d = await api(`/api/debate/${id}${S.data?.id === id && S.data.tag ? `?tag=${S.data.tag}` : ""}`, undefined, REMOTE() ? 30000 : 0); syncClock(d.clock, t0); if (d.same) { if (S.data?.id !== id) { S.tickAt = 0; return; } d = S.data; } offline(false); if (S.current !== id) return;
    const was = S.data?.id === id ? S.data.running : undefined; S.data = d;
    try { render(d); } catch (e) {   // 匯入的檔案欄位不對：只有這一場看不到，不能說成連不上 App
      console.error(e); S.sig = "";
      $("feed").innerHTML = `<div class="card surface"><h3>這一場的內容沒辦法顯示</h3><p class="desc">紀錄的格式不對，可能是匯入的檔案壞了。其他討論不受影響，不需要的話可以在左邊清單刪除這一場。</p></div>`;
    }
    const ids = d.participants.map((p) => p.ai).filter((a) => AIS[a]);
    if (was !== undefined && was !== d.running) loadHistory();   // 左邊清單的狀態要跟著變
    if (was && !d.running) loadInfo(true, ids);   // 討論結束 → 更新剩餘額度
    else if (d.running && d.quota?.mode !== "percent" && Date.now() - (S.infoAt || 0) > 90000) loadInfo(true, ids);   // % 模式引擎自己會量，不用再查
  } catch (e) {
    if (e instanceof TypeError) offline(true);   // 連線失敗；伺服器回的錯誤照常顯示
    else if (S.current === id && S.lastErr !== e.message) { S.lastErr = e.message; toast(e.message, true); }
  } finally { S.ticking = false; if (!S.tickAt) tick(); }   // 讀到一半時按了按鈕：手上這份是舊的，馬上再讀一次，不等下一輪
}
$("rerunBtn").onclick = async () => {
  if (!S.data) return;
  if (!confirm("全部重跑？\n\n會用同樣的題目、AI 和設定，從頭再來一次，並重新讀取附加檔。\n會重新使用額度；這一場會留在歷史紀錄。" + (S.data?.direct?.kind === "code" ? "\n\nAI 會直接修改資料夾裡目前的檔案。" : ""))) return;
  $("rerunBtn").disabled = true;
  try { openSession((await askReuse((reuse) => api(`/api/debate/${S.current}/rerun`, { reuse }))).id); loadHistory(); } catch (e) { toast(e.message, true); }
  $("rerunBtn").disabled = false;
};
$("pauseBtn").onclick = async () => {
  if (!S.current || !S.data) return; const on = !S.data.paused;
  try { await api(`/api/debate/${S.current}/pause`, { on }); toast(waiting(S.data) ? (on ? "已暫停：可以先回答，按「繼續」後 AI 才會開始" : "已取消暫停：送出回答後 AI 就會開始") : on ? "AI 做完手上這一步才會暫停，審查可能要好幾分鐘。要馬上停請按「停止」" : "繼續執行"); } catch (e) { toast(e.message, true); }
  S.sig = ""; S.tickAt = 0; tick();
};
$("stopBtn").onclick = async () => {
  if (!S.current || !S.data) return;
  const coding = S.data?.stage === "coding", doc = !!S.data?.code?.doc, rsi = shortTopic(S.data?.topic || "") !== S.data?.topic;
  if (rsi && !confirm("停止整個 RSI？\n\n這一場是 RSI 開的，停下來之後後面幾輪也不會跑。已經通過的改進會留著。")) return;
  if (coding && !rsi && !confirm(doc ? "停止製作？\n\n正在跑的 AI 會立刻被結束，做好的部分會保留，之後可以按「繼續製作」。" : "停止寫程式？\n\n正在跑的 AI 會立刻被結束，已經改好的檔案會保留。\n之後可以在 App 外修改檔案，再按「重新讀取檔案」→「繼續寫程式」。")) return;
  const idle = waiting(S.data); if (idle && !confirm("停止這場討論？\n\n這些問題就不用回答了，已經打的回答不會保留。\n之後還可以按「繼續討論」。")) return;
  try { await api(`/api/debate/${S.current}/stop`, {}); } catch (e) { return toast("停止失敗：" + e.message, true); }
  S.sig = ""; S.tickAt = 0; tick(); if (idle) loadHistory();
  toast(rsi ? "正在停止 RSI…" : idle ? "已停止" : coding ? "正在停止…" : "會在目前這位 AI 說完後停止");
};

$("sayBar").onsubmit = async (e) => {
  e.preventDefault();
  const text = $("sayText").value.trim(), btn = $("sayBar").querySelector(".primary"); const t = S.say, folder = t.folder; if ((!text && !t.files.length && !folder) || !S.current) return;
  if (S.reading) return toast("檔案還在讀取，請稍等一下再按", true);
  const sent = [...t.files];
  btn.disabled = true;   // 讀大檔案要幾秒：不要重複送出
  try { await api(`/api/debate/${S.current}/say`, { text, files: sendable(sent), folder }); if (S.say === t && $("sayText").value.trim() === text) $("sayText").value = ""; t.files = t.files.filter((f) => !sent.includes(f)); if (t.folder === folder) t.folder = ""; renderSpot(t);   // 等待時又打的字、換到另一場選的檔案要留著
    toast("收到，下一個發言的 AI 就會看到"); S.sig = ""; S.tickAt = 0; tick(); } catch (x) { toast(x.message, true); } finally { btn.disabled = false; }
};

// 填的是新的上限 → 要加（正）或減（負）多少；已經超用時，加是從目前用量往上算（跟引擎一樣）
const capDiff = (v, cap, used) => { const n = parseFloat(v); return !(n >= 0) ? 0 : Math.round((n > cap ? Math.max(n - Math.max(cap, used), 0) : n - cap) * 10) / 10; };
const adding = new Set(); let addLine = Promise.resolve();   // 只鎖正在加的那個 AI；送出排隊，等使用者回答時電腦一次只收一個
$("crew").onclick = async (e) => {
  const btn = e.target.closest("[data-addq]"), ai = btn?.dataset.addq, d = S.data, key = `${d?.id} ${ai}`; if (!ai || !d || adding.has(key)) return;
  const q = d.quota, coding = d.stage === "coding", cap = ((coding && d.code.caps) || q.caps)[ai] || {}, out = isOut(d, ai), name = AIS[ai]?.name || ai;
  const pct = q.mode === "percent" && cap.pct && (out || ai in (q.start || {}));   // 查不到 % 的 AI 用 tokens 算
  const used = pct ? q.used?.[ai] || 0 : tokUsed(d, ai, coding), now = (pct ? cap.pct : cap.tok) || 0, u = pct ? "%" : " tokens";
  const v = prompt(`${name} 的額度上限要改成多少${pct ? " %" : " tokens"}？\n\n現在上限 ${pct ? now : fmt(now)}${u}，這場已用 ${pct ? used : fmt(used)}${u}。${out ? `\n${name} 已經退出，填比 ${pct ? Math.max(now, used) : fmt(Math.max(now, used))}${u} 高就會回來。` : "\n填高就是加，填低就是減。降到已經用掉的量，它就會停下來。"}${pct && shortTopic(d.topic) !== d.topic ? "\nRSI「整次最多」的上限也會一起改。" : ""}`, now);
  if (v === null) return;
  const by = capDiff(v, now, used); if (!by) return toast(+v > now ? `要填比已經用掉的 ${pct ? used : fmt(used)}${u} 高` : "上限沒有改變", true);
  adding.add(key); Object.assign(btn, { disabled: true, textContent: "處理中…" }); if (by > 0) toast(`正在替 ${name} 加額度，要先查剩餘額度…`);   // 電腦要問官方工具還剩多少，可能要好幾秒
  try { await (addLine = addLine.catch(() => {}).then(() => api(`/api/debate/${d.id}/add-quota`, { ai, [pct ? "pct" : "tok"]: by }))); toast(`已${by < 0 ? "降低" : "提高"} ${name} 的額度上限`); } catch (x) { toast(x.message, true); }
  adding.delete(key); S.sig = S.crew = ""; S.tickAt = 0; tick();   // crew 清掉才一定會重畫，按鈕不會卡在鎖住
};

const isOut = (d, ai) => !!d.left && ai in d.left;   // 額度到了、已退出討論的 AI
const label = (d, ai, coding) => { const p = d.participants.find((x) => x.ai === ai); if (!p) return (AIS[ai] || LEGACY[ai])?.name || ai; const r = coding ? (d.code?.doc ? docRole(d, ai) : d.code?.writer === ai ? "寫程式的人" : "審查員") : p.role === "custom" ? p.custom : S.config.roles?.[p.role] || ""; return `${(AIS[ai] || LEGACY[ai] || { name: ai }).name}${r ? `・${r}` : ""}`; };
// 做簡報 / Word 的分工（順序跟引擎的製作順序一樣）
const DOC_JOBS = { copy: "文案", layout: "排版", image: "圖片", sheet: "表格" };
const docRole = (d, ai) => d.code.doc.draw ? "畫圖的人" : Object.keys(DOC_JOBS).filter((j) => [].concat(d.code.doc.roles[j]).includes(ai)).map((j) => DOC_JOBS[j]).join("、") || "審稿的人";
// 共識度 = 幾個 AI 接受目前這一版（跟後端 consensus 一樣從最後往前數）。不看文字像不像：同一份規劃寫短一點不代表不同意
function consensusScore(d) {
  if (d.status === "consensus") return [100, "共識度 100%"];
  const on = d.participants.filter((p) => !isOut(d, p.ai)).map((p) => p.ai), m = d.messages.filter((x) => x.kind === "debate" && !x.cut && on.includes(x.agent));
  if (!m.length) return [0, "共識度"];
  if (m[m.length - 1].stance === "open") return [0, "共識度：各自提出答案中"];
  const yes = new Set(); for (let i = m.length - 1; i >= 0; i--) { yes.add(m[i].agent); if (m[i].stance !== "agree") break; }
  if (on.length > 1 && yes.size >= on.length) return [95, "共識度：都接受目前這一版" + (d.running ? "，還在確認" : "")];
  return [Math.round((yes.size / on.length) * 100), `共識度：${yes.size}／${on.length} 個 AI 接受目前這一版`];
}
const STEPS = ["提問", "AI 分析", "釐清細節", "討論", "答案", "一起寫程式"];
const isStuck = (d) => d.stuck_from != null && (d.q_from || 0) >= d.stuck_from;   // 討論到一半卡住才問的
function stageIndex(d) { if (d.stage === "awaiting_user" && isStuck(d)) return 3; return { analysis: 1, awaiting_user: 2, debate: 3, done: 4, coding: 5, code_done: 5 }[d.stage] ?? 1; }

function diffHtml(t) {
  return esc(t).split("\n").map((l) => `<span class="${l.startsWith("+") && !l.startsWith("+++") ? "a" : l.startsWith("-") && !l.startsWith("---") ? "d" : l.startsWith("@@") ? "h" : ""}">${l || " "}</span>`).join("");
}
// AI 之間用的精確版：預設收起來，想看細節再打開（重畫時保留展開狀態）
function techBox(key, title, inner) { return `<details class="tech" data-fold="${esc(key)}"><summary>${title}</summary><div class="tech-in">${inner}</div></details>`; }
// 這個答案靠什麼成立：幾個來源由 App 數，AI 的人數不算證據
const basisList = (xs) => `<ul class="claims">${xs.map((x) => { const n = x.from.length, redo = { 確認: "抽查過：重新做的結果一樣", 改正: "抽查後改正過", 未確認: "抽查時得到不同的答案，還不能確定" }[x.redo];
  const [cls, name] = x.redo === "未確認" ? ["low-t", "還不能確定"] : n > 1 ? ["ok-t", "兩個以上來源"] : n ? ["mid-t", "只有一個來源"] : [x.redo && !x.fact ? "mid-t" : "low-t", x.fact ? "只有 AI 這樣說" : "AI 推算的"];
  return `<li><b class="${cls}">${name}</b> ${esc(x.item)}　${esc(x.now)}<small>${esc([n ? x.from.join("、") : "沒有外部證據", redo].filter(Boolean).join("；"))}</small></li>`; }).join("")}</ul>`;
const claimList = (cs) => `<ul class="claims">${cs.map((c) => `<li><b class="${!c.ok ? "low-t" : c.why ? "mid-t" : "ok-t"}">${!c.ok ? "沒有依據" : c.why ? "沒有核對" : "已核對"}</b> ${esc(c.text)}<small>${esc([c.source, c.why].filter(Boolean).join("：") + (c.quote ? `　${c.found ? "App 在網頁找到：" : ""}「${c.quote}」` : ""))}</small></li>`).join("")}</ul>`;
const readsTag = (m) => m.reads?.length ? `<span class="tag" title="${esc(m.reads.map((x) => (x[0] === "?" ? "找「" + x.slice(1) + "」" : x)).join("\n"))}">看了 ${m.reads.length} 處程式</span>` : "";
function msgHtml(d, m) {
  if (m.kind === "note") return `<div class="note">${esc(plain(m.body))}</div>`;
  if (m.kind === "syntax") {   // 自動語法檢查結果
    const list = (m.errors || []).map((e) => `<li><code>${esc(e.path)}</code> 第 ${esc(e.line)} 行：${esc(e.msg)}</li>`).join("");
    return `<div class="syntax-card ${m.ok ? "ok" : "bad"} surface"><b>${esc(plain(m.body))}</b>${list ? `<ul>${list}</ul>` : ""}</div>`;
  }
  if (m.kind === "web") {   // ego 查到的資料：只顯示標題與網址文字（不做成連結，避免 App 視窗被導到外部網站）
    const by = (m.by || "AI").split(",").map((k) => AIS[k]?.name || k).join("、");
    const items = (m.results || []).map((it) => `<div class="web-q"><b>${esc(it.q)}</b>${(it.hits || []).length ? (it.hits || []).map((h) => `<div class="web-hit" title="${esc(h.url)}"><span>${esc(h.title || h.url)}</span><small>${esc(h.url)}</small></div>`).join("") : `<small class="dim">${esc(it.error || "沒有找到可讀的公開網頁")}</small>`}</div>`).join("");
    return `<div class="web-card surface"><div class="web-head">應 ${esc(by)} 要求，用 ego 瀏覽器查了資料</div>${items}</div>`;
  }
  const who = m.agent === "user" ? "user" : m.agent;
  const name = m.agent === "user" ? "你" : m.kind === "doc" ? `${(AIS[m.agent] || LEGACY[m.agent] || { name: m.agent }).name}・${m.job === "vote" ? "投票" : DOC_JOBS[m.job] || "製作"}` : label(d, m.agent, ["code", "review"].includes(m.kind));
  let tag = "", extra = "";
  if (m.kind === "analysis") {
    tag = `<span class="tag">分析</span>`;
    if (m.questions?.length) extra = `<div class="qlist"><b>想問你的問題</b><ol>${m.questions.map((q) => `<li>${esc(q.q)}</li>`).join("")}</ol></div>`;
  } else if (m.kind === "debate") {
    tag = m.stance === "open" ? `<span class="tag">提出答案</span>` : `<span class="tag ${m.stance === "agree" ? "ok" : "bad"}">${m.stance === "agree" ? "同意" : "反駁"}</span>`;
    tag += readsTag(m);
    if (m.claims?.length) { const bad = m.claims.filter((c) => !c.ok).length, good = m.claims.filter((c) => c.ok && !c.why).length; tag += (good ? `<span class="tag ok">${good} 項依據已核對</span>` : "") + (bad ? `<span class="tag bad">${bad} 項沒有依據</span>` : ""); }
    if (m.proposal && !m.plain) extra = `<div class="proposal"><b>目前提案</b>${esc(m.proposal)}</div>`;
    if (m.claims?.length) extra += techBox(`c${d.messages.indexOf(m)}`, "看依據", claimList(m.claims));
  } else if (m.kind === "code") {
    tag = `<span class="tag">寫程式</span>`;
    extra = `<div class="files">${(m.changed || []).map((f) => `<span class="${f.status}">${f.status} ${esc(f.path)}</span>`).join("") || "<span>（目前沒有變更）</span>"}</div>` +
      (m.diff ? `<details class="diff" data-fold="d${d.messages.indexOf(m)}"><summary>查看程式變更（diff）</summary><pre>${diffHtml(m.diff)}</pre></details>` : "");
  } else if (m.kind === "doc") tag = m.job === "vote" ? "" : `<span class="tag">交出${DOC_JOBS[m.job] || "成品"}</span>`;
  else if (m.kind === "review") {
    tag = `<span class="tag ${m.approve ? "ok" : "bad"}">${m.approve ? (d.code?.doc ? "審稿通過" : "審查通過") : "要求修改"}</span>` + readsTag(m);
    if (!m.approve && m.issues?.length) {
      const list = `<ul class="issues">${m.issues.map((i) => `<li>${esc(i)}</li>`).join("")}</ul>`;
      extra = m.body ? techBox(`r${d.messages.indexOf(m)}`, d.code?.doc ? `要改的 ${m.issues.length} 個地方` : `請寫程式的 AI 修正的 ${m.issues.length} 個地方（技術細節）`, list) : list;
    }
  } else if (m.kind === "answers") tag = `<span class="tag">回答細節</span>`;
  else if (m.kind === "feedback") tag = `<span class="tag">修正意見</span>`;
  else if (m.kind === "say") tag = `<span class="tag">補充</span>`;
  const L = m.agent === "user" ? esc((S.user?.name || "你")[0]) : (AIS[m.agent] || LEGACY[m.agent])?.L || "";
  return `<div class="msg ${who}"><div class="avatar ${who}">${L}</div><div class="bubble"><div class="who">${esc(name)}${tag}${m.tokens ? `<small>${fmt(m.tokens)} tokens</small>` : ""}</div><div class="md">${md(m.plain || m.body)}</div>${extra}${m.plain && m.plain !== m.body ? techBox(`m${d.messages.indexOf(m)}`, "看 AI 之間的原文", `<div class="md">${md(m.body)}</div>${m.proposal ? `<div class="proposal"><b>目前提案</b>${esc(m.proposal)}</div>` : ""}`) : ""}</div></div>`;
}

// 這一段用了多少 token（寫程式從那一段開始算，跟引擎的 ai_tokens 一致）
const tokUsed = (d, id, coding) => coding ? (d.code.by?.[id] || 0) - (d.code.seg_by?.[id] || 0) : (d.usage[id]?.in || 0) + (d.usage[id]?.out || 0);
function budgetBar(pct) { $("budgetFill").style.width = pct + "%"; $("budgetFill").classList.toggle("high", pct >= 80); }
function render(d) {
  $("arenaTopic").textContent = shortTopic(d.topic);
  const si = stageIndex(d);
  document.querySelector(".meter").classList.toggle("hidden", !!d.direct);
  $("stepper").innerHTML = STEPS.map((t, i) => {
    if (d.direct && i > 0 && i < 5) return "";
    if (i === 5 && d.code?.doc) t = "做成文件";
    if (i === 5 && (d.draw || d.code?.doc?.draw)) t = "畫圖和投票";
    if (i === 5 && !d.draw && d.needs_code === false && si < 5) return `<span class="step skip" title="AI 判斷這個問題不需要寫程式">不需寫程式</span>`;
    if (i === 5 && !d.draw && d.needs_code === true && si === 4 && !d.running) return `<span class="step next">${t}</span>`;
    return `<span class="step ${i < si || (i === si && !d.running && d.stage !== "awaiting_user" && i !== 5) ? "done" : i === si ? "now" : ""}">${t}</span>`;
  }).join("");
  // 目前真正在執行的 AI：用引擎記錄的 phase_ai；舊紀錄沒有這個欄位才從狀態文字猜
  const who = d.running && !d.phase_ai ? (d.phase.match(/Claude|ChatGPT|Gemini/) || [""])[0] : "";
  const speaking = !d.running || d.paused ? [] : Object.keys(AIS).filter((k) => (d.phase_ai ? d.phase_ai.split(",").includes(k) : AIS[k].name === who));
  const canAdd = (d.running || waiting(d)) && ["analysis", "awaiting_user", "debate", "coding"].includes(d.stage) && d.quota?.caps && (d.quota.mode !== "percent" || Object.keys(d.quota.start || {}).length);
  const crew = d.participants.map((p) => { const u = d.usage[p.ai] || { in: 0, out: 0 }; const out = isOut(d, p.ai); return `<div class="mem ${speaking.includes(p.ai) ? "speaking" : ""}${out ? " out" : ""}"${out ? ` title="${esc(d.left[p.ai])}"` : ""}><div class="avatar ${p.ai}">${(AIS[p.ai] || LEGACY[p.ai] || { L: "?" }).L}</div><div><b>${esc(label(d, p.ai, d.stage === "coding"))}</b><small>${out ? "已退出 · " : ""}${fmt(u.in + u.out)} tokens${out ? "" : quotaShort(p.ai, d)}</small>${canAdd ? `<button type="button" class="btn ghost tiny" data-addq="${p.ai}" aria-label="調整 ${esc(label(d, p.ai, false))} 的額度"${adding.has(`${d.id} ${p.ai}`) ? " disabled>處理中…" : ">調整額度"}</button>` : ""}</div></div>`; }).join("");
  if (S.crew !== crew) $("crew").innerHTML = S.crew = crew;   // 沒變就不重畫：剛好按下去時按鈕才不會被換掉
  const [sc, scText] = consensusScore(d); $("meterFill").style.width = sc + "%"; $("meterLabel").textContent = scText;
  drawClock(d);
  const coding = d.code && ["coding", "code_done"].includes(d.stage);
  const q = d.quota || {};
  if (q.caps) {
    // 每個 AI 各自：% 模式顯示「用了幾 % / 分配的 %」，查不到 % 的顯示 Token
    const caps = (coding && d.code.caps) || q.caps, parts = [], ratios = [];
    for (const p of d.participants) {
      const name = (AIS[p.ai] || { name: p.ai }).name, cap = caps[p.ai] || {};
      if (q.mode === "percent" && q.start && p.ai in q.start && cap.pct) {
        const u = q.used?.[p.ai] || 0; parts.push(`${name}${winName(p.ai) && " " + winName(p.ai)} ${u}% / ${cap.pct}%`); ratios.push(u / cap.pct);
      } else if (cap.tok) {
        const u = tokUsed(d, p.ai, coding);
        parts.push(`${name} ${fmt(u)} / ${fmt(cap.tok)}`); ratios.push(u / cap.tok);
      }
    }
    const r = Math.min(100, Math.max(0, ...ratios) * 100);
    $("budgetName").textContent = d.code?.doc?.draw ? "畫圖額度" : d.code?.doc ? "做文件額度" : coding ? "寫程式額度" : "討論額度";
    budgetBar(r);
    $("budgetText").textContent = parts.join("　·　") || "查詢額度中…";
  } else {   // 舊紀錄：整場共用一個 Token 上限
    const used = coding ? d.code.used : Object.values(d.usage).reduce((a, u) => a + u.in + u.out, 0);
    const cap = coding ? d.code.budget : d.token_budget;
    $("budgetName").textContent = coding ? "寫程式 Token" : "討論 Token";
    budgetBar(Math.min(100, (used / cap) * 100));
    $("budgetText").textContent = `${fmt(used)} / ${fmt(cap)}`;
  }
  const live = d.running || waiting(d); $("stopBtn").classList.toggle("hidden", !live); $("pauseBtn").classList.toggle("hidden", !live); $("pauseBtn").textContent = d.paused ? "繼續" : "暫停"; $("rerunBtn").classList.toggle("hidden", live);
  const bar = $("sayBar"); if (bar.dataset.id !== d.id) { bar.dataset.id = d.id; $("sayText").value = ""; S.say = newSpot("sayFiles"); renderSpot(S.say); }
  bar.classList.toggle("hidden", !d.running && !$("sayText").value && !S.say.files.length && !S.say.folder);   // 打到一半剛好結束：留著，字才不會不見
  $("stopBtn").textContent = d.stage !== "coding" ? "停止" : d.code?.doc ? "停止製作" : "停止寫程式";

  // 只有內容改變才重畫（保留使用者正在輸入的內容）
  // speaking 也要算進去：換下一個 AI 時訊息數不變，「輸入中」的頭像仍要跟著換
  const sig = `${d.messages.length}|${d.stage}|${d.status}|${d.running}|${d.paused}|${speaking}|${d.q_from || 0}|${d.code?.status}|${d.code?.folder}|${d.gone}|${d.error}|${(d.code?.changed || []).map((f) => f.status + f.path).join()}|${(d.code?.plan || []).map((x) => (x.done ? 1 : x.you ? 2 : 0)).join("")}`;
  if (sig === S.sig) return; S.sig = sig;
  const ended = S.ran && !d.running; S.ran = d.running;
  const feed = $("feed"), first = !feed.childElementCount, atBottom = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 120;
  const keep = {}; feed.querySelectorAll("[data-keep]").forEach((el) => (keep[el.dataset.keep] = el.type === "checkbox" ? el.checked : el.value));
  const todo = feed.querySelector("[data-todo]")?.open;
  const folds = new Set([...feed.querySelectorAll("details[data-fold][open]")].map((el) => el.dataset.fold));
  let html = d.messages.map((m) => msgHtml(d, m)).join("");
  if (d.running && d.stage === "coding" && /寫程式/.test(d.phase)) html += liveCodeCard(d);
  else if (d.running && !d.paused) html += (speaking.length ? speaking : ["system"]).map((w) => `<div class="msg ${w}"><div class="avatar ${w}">${AIS[w]?.L || "…"}</div><div class="bubble typing"><i></i><i></i><i></i></div></div>`).join("");
  const failed = !d.running && (d.status === "error" || (d.stage === "code_done" && d.code?.status === "error"));
  if (d.error || failed) html += `<div class="error-box">${esc(plain(d.error) || "發生未知的錯誤")}${failed ? `<div class="retry-row"><small>${d.code?.doc ? "會重新讀取設定，把還沒做完的部分做完。" : d.stage === "code_done" ? "會從出錯的地方接著寫，寫好的不用重來。會花 AI 額度。" : "可以先到 AI 卡片換模型或重新登入。會重新讀取設定、規則檔和附加檔，從出錯的地方接著跑，前面的不用重來。"}</small>${d.stage === "code_done" && !d.code?.doc && d.error_ai === d.code?.writer ? "" : dropBtn(d, d.error_ai)}<button class="btn primary" id="retryBtn">重新讀取並繼續</button></div>` : ""}</div>`;
  if (d.stage === "awaiting_user" && !d.running && !failed) html += clarifyCard(d);
  // 用函式當取代內容：卡片裡有「$1.78」這種金額時，字串取代會把 $1 當成特殊符號，插入沒關閉的標籤，把後面的卡片整個吞掉
  if (d.final && d.final.kind !== "direct" && ["done", "coding", "code_done"].includes(d.stage)) html = /<div class="note">開始(共同寫程式|製作文件|畫圖)/.test(html) ? html.replace(/<div class="note">開始(共同寫程式|製作文件|畫圖)/, (m) => finalCard(d) + m) : html + finalCard(d);   // 匯入的紀錄有寫程式的訊息、但沒有 d.code
  const isRsi = shortTopic(d.topic) !== d.topic;   // RSI 的討論改的是副本，由 RSI 接著做：不給「開始寫程式」「還原」這些按鈕
  if (isRsi && !d.running) html += rsiCard(d);
  const made = d.stage === "code_done";
  if (d.gone && !isRsi) html += goneBox(d);   // 後面的按鈕都要用到這個資料夾，所以放最前面
  if (!isRsi && !d.running) {   // 順序：先說結果，再問要不要接著做，最後才是另外可以做的事
    if (made) html += !d.code?.doc ? codeDoneCard(d) : d.code.doc.draw ? drawDoneCard(d) : docDoneCard(d);
    if (d.quota?.caps && (made ? d.code?.status === "limit" : d.stage === "done" && d.final && !["consensus", "direct"].includes(d.final.kind))) html += extendCard(d, made);
    if (d.stage === "done" || (made && !d.draw && d.code?.doc && !d.direct)) html += d.needs_code === false && !S.forceCode?.[d.id] ? noCodeCard() : codeStartCard(d);
    if (d.stage === "done" && d.final) html += docStartCard(d) + drawStartCard(d);
  }
  feed.innerHTML = html;
  feed.querySelectorAll(".typing i").forEach((el) => { el.style.animationDelay = `-${Date.now() % 1200}ms`; });   // 重畫後接著原本的節奏閃，不會從頭來
  feed.querySelectorAll("[data-keep]").forEach((el) => { const v = keep[el.dataset.keep]; if (v != null) el[el.type === "checkbox" ? "checked" : "value"] = v; });
  feed.querySelectorAll("details[data-fold]").forEach((el) => { if (folds.has(el.dataset.fold)) el.open = true; });
  const box2 = feed.querySelector("[data-todo]"); if (box2 && todo !== undefined && !ended) box2.open = todo;   // 使用者自己收起或打開的要留著
  bindCards(d);
  // 往上翻著看的時候不要被拉走；打開已結束的、或剛結束：直接停在結論
  if (!atBottom) return;
  const fin = (first || ended) && !d.running && feed.querySelector(d.stage === "done" ? ".final" : ".error-box,.end-card");
  if (fin) fin.scrollIntoView({ block: "start" }); else feed.scrollTop = feed.scrollHeight;
}

// 寫程式中：即時顯示經過時間與已經改了哪些檔案（AI 要整段寫完才會回報，避免看起來像卡住）
// 要做的項目：寫程式的 AI 做完一項，App 打一個勾
function planBox(c, open) {
  const p = c.plan || []; if (!p.length) return "";
  return `<details class="todo" data-todo${open ? " open" : ""}><summary>要做的項目：做好 ${p.filter((x) => x.done).length}／${p.length}</summary><ul>${p.map((x) => `<li class="${x.done ? "ok" : ""}">${x.done ? "✓" : "○"} ${!x.done && x.you ? "請你確認：" : ""}${esc(x.text)}</li>`).join("")}</ul></details>`;
}
function liveCodeCard(d) {
  const w = d.code.writer, files = d.code.changed || [];
  return `<div class="live-code surface" id="liveCode"><div class="lc-head"><div class="avatar ${w}">${AIS[w]?.L || ""}</div>
    <div><b>${esc((AIS[w] || { name: w }).name)} 正在寫程式</b><small>寫一個完整功能通常要 3～15 分鐘，關掉視窗也會在背景繼續做</small></div><span class="lc-clock">${S.clock || ""}</span></div>
    <div class="lc-bar"><i></i></div>
    <div class="files">${files.length ? files.map((f) => `<span class="${f.status}">${f.status} ${esc(f.path)}</span>`).join("") : "<span>正在閱讀專案、規劃要改的地方…</span>"}</div>${planBox(d.code, true)}</div>`;
}
// 細節問題：建議選項可以複選，輸入框是額外補充；第二輪以後是追問（只顯示這一批的題目）
function clarifyCard(d) {
  const q0 = d.q_from || 0, follow = q0 > 0, picked = S.answers.pick || {};
  const stuck = isStuck(d);
  return `<div class="card surface"><h3>${stuck ? "AI 們討論不出結果，需要你決定" : follow ? "AI 們看完你的回答，還想再確認幾件事" : "AI 們想先問清楚幾件事"}</h3><p class="desc">${stuck ? "大家一直在爭同一個問題，沒有新的依據了。你決定之後，討論會照你的意思繼續。" : ""}回答越具體，答案越貼近你要的。建議選項<b>可以複選</b>，也可以在下面自己補充；不想回答的題目留空就好。AI 要你提供檔案時，按左下角的「附加檔案或資料夾」，或直接拖進來。</p>
    ${d.questions.slice(q0).map((q, k) => { const i = q0 + k, sel = picked[i] || [];
      return `<div class="qa"><div class="q">${k + 1}. ${esc(q.q)}${q.options?.length ? `<small class="multi-hint">可複選</small>` : ""}</div>
      ${q.options?.length ? `<div class="opts-row">${q.options.map((o) => `<button class="chip ${sel.includes(o) ? "sel" : ""}" data-q="${i}" data-opt="${esc(o)}" aria-pressed="${sel.includes(o)}">${esc(o)}</button>`).join("")}</div>` : ""}
      <input data-keep="ans${i}" data-ans="${i}" placeholder="${q.options?.length ? "其他補充（可不填）…" : "你的回答…"}"></div>`; }).join("")}
    <div class="attach-list hidden" id="cardFiles"></div>
    <div class="row end">${cardPlus()}<button class="btn ghost" id="skipBtn">${stuck ? "略過，讓 AI 自己決定" : "略過，讓 AI 自行假設"}</button><button class="btn primary" id="answerBtn">送出回答</button></div></div>`;
}
// 一題的回答 = 選了的選項（依原本順序）+ 自己補充的文字
function answerOf(d, i) {
  const sel = (S.answers.pick || {})[i] || [], opts = (d.questions[i]?.options || []).filter((o) => sel.includes(o));
  const extra = (document.querySelector(`[data-ans="${i}"]`)?.value || "").trim();
  return [opts.join("、"), extra].filter(Boolean).join("；");
}
// 簽核列：每個 AI 最後的立場（共識時，沒表態「同意」的那位就是大家同意的提案者）
function signRow(d) {
  const last = {}; d.messages.forEach((m) => { if (m.kind === "debate") last[m.agent] = m; });
  if (!Object.keys(last).length) return "";
  return `<div class="sign" aria-label="每個 AI 的立場">${d.participants.map((p) => {
    const m = last[p.ai], yes = m?.stance === "agree", out = isOut(d, p.ai);
    const say = !m ? "沒有發言" : yes ? "同意" : d.final.kind === "consensus" && !out ? "提出這個結論" : d.final.alone ? "只有它答完" : "有不同意見";
    return `<div class="${!m ? "" : yes || say === "提出這個結論" ? "yes" : "no"}${out ? " out" : ""}"><span class="avatar sm ${p.ai}">${(AIS[p.ai] || LEGACY[p.ai] || { L: "?" }).L}</span><span>${esc((AIS[p.ai] || LEGACY[p.ai] || { name: p.ai }).name)}<small>${out ? "已退出，" : ""}${say}</small></span></div>`;
  }).join("")}</div>`;
}
function finalCard(d) {
  const f = d.final, titles = { consensus: d.participants.some((p) => isOut(d, p.ai)) ? "結論：留下的 AI 都同意" : "結論：全員同意", limit: "結論：到上限時整理", deadlock: "結論：意見沒有再變動，提前整理", stopped: "結論：停止時的進度" };
  const used = Object.values(d.usage).reduce((a, u) => a + u.in + u.out, 0), cost = d.usage.claude?.cost || 0;
  return `<div class="final surface ${f.kind}"><h3>${titles[f.kind] || "結論"}</h3>${f.alone ? `<div class="unres"><b>只有一個 AI 回答，沒有互相核對。</b>其他 AI 沒有答完。重要的內容請自己再確認，或按下面的「繼續討論」再試一次。</div>` : ""}<div class="md">${md(f.text || "（無）")}</div>
    ${f.unresolved ? `<div class="unres"><b>仍有分歧</b><div class="md">${md(f.unresolved)}</div></div>` : ""}
    ${f.unsure?.length ? `<div class="unres"><b>App 查核：這些說法沒有依據，請不要直接採用</b>${claimList(f.unsure)}</div>` : ""}
    ${f.basis?.length ? `<div class="unres"><b>這個答案靠什麼成立</b><div class="hint small">AI 都同意不等於正確。沒有外部證據的，重要時請自己再查。</div>${basisList(f.basis)}</div>` : ""}
    ${f.checked === 0 && !f.unsure?.length && !f.basis?.length ? `<div class="hint small">App 查核：這個結論沒有附上 App 能核對的資料，重要的內容請自己再確認。</div>` : ""}
    ${f.detail && f.detail !== f.text ? techBox("final", "看詳細版（各 AI 最後的提案原文）", `<div class="md">${md(f.detail)}</div>`) : ""}
    ${f.note ? `<div class="hint small">${esc(f.note)}</div>` : ""}
    ${f.reason ? `<div class="hint small">停止原因：${esc(plain(f.reason))}</div>` : ""}
    ${signRow(d)}
    <div class="stats">${d.messages.filter((m) => m.kind === "debate").length} 則討論 · ${fmt(used)} tokens${cost ? ` · Claude 約 $${cost.toFixed(4)}` : ""}</div></div>`;
}
// 到上限停下、還不滿意：替每個 AI 再加額度，從中斷的地方繼續
// 讓某個 AI 先退出、其他 AI 繼續（退出後至少要剩兩個 AI）
function dropBtn(d, ai) {
  const on = d.participants.filter((p) => !isOut(d, p.ai));
  return ai && on.length > 2 && on.some((p) => p.ai === ai) ? `<button class="btn ghost" id="dropBtn" data-ai="${ai}">讓 ${esc((AIS[ai] || { name: ai }).name)} 退出，其他繼續</button>` : "";
}
// 按「繼續」之前的核對內容：誰參加、額度用到哪、每次大約多少、會不會自動續加
// fresh：剛查到的 {now: 帳號剩幾 %, used: 這場已用幾 %}
function extendSummary(d, extra, auto, fresh) {
  const coding = d.stage === "code_done", q = d.quota || {}, caps = (coding && d.code.caps) || q.caps || {}, rounds = +$("extRounds").value;
  const back = (id) => (extra[id]?.pct || extra[id]?.tok) > 0, on = d.participants.filter((p) => !isOut(d, p.ai) || (!coding && back(p.ai)));
  const lines = d.participants.map((p) => {
    const name = (AIS[p.ai] || { name: p.ai }).name, cap = caps[p.ai] || {}, add = extra[p.ai] || {};
    if (!on.includes(p)) return `・${name}：已退出，不參加`;
    const last = coding ? null : d.messages.filter((m) => m.kind === "debate" && m.agent === p.ai).pop();
    const pct = add.pct !== undefined, u = pct ? fresh.used?.[p.ai] ?? 0 : tokUsed(d, p.ai, coding), now = fresh.now?.[p.ai];
    const over = pct && add.pct > 0 && u > cap.pct;   // 已經超用：從目前用量往上加（跟引擎一樣）
    const more = pct ? Math.max(0, Math.round(Math.min((over ? u : cap.pct) + add.pct - u, (now ?? 100) - 2) * 10) / 10) : Math.max((cap.tok || 0) - u, 0) + (add.tok || 0);   // 帳號剩 2% 一定會停
    const quota = pct ? `最多還能用 ${more}%（${coding ? (d.code.doc ? "做文件" : "寫程式") : "這場"}已用 ${u}%，上限 ${over ? `從 ${u}%` : `${cap.pct}%`}${add.pct ? ` + ${add.pct}%` : ""}），帳號${winName(p.ai) && " 5 小時內"}現在剩 ${now == null ? "多少查不到" : now + "%"}`
      : `最多還能用 ${fmt(more)} tokens（已用 ${fmt(u)}）`;
    return `・${name}：${quota}${last?.tokens ? `，上次發言 ${fmt(last.tokens)} tokens` : ""}`;
  });
  return [coding ? `繼續${d.code.doc ? "製作" : "寫程式"}前，請核對：` : "繼續討論前，請核對：", "",
    coding ? (on.length > 1 ? !rounds ? "不審稿，做完就好" : `再${d.code.doc ? "審稿" : "審查"} ${rounds} 輪` : "只有一個 AI，沒有別人檢查") : d.endless?.on ? "無限討論：不限輪數，要按停止或額度到上限才會停" : `再討論 ${rounds} 輪，最多 ${rounds * on.length} 次發言`, ...lines,
    auto.on ? `・自動續加：開。到上限會自己再加，每次 +${auto.pct}%（查不到 % 的 +${fmt(auto.tok)} tokens），最多 ${auto.max} 次` : "・自動續加：關", "", "確定開始？"].join("\n");
}
function extendCard(d, coding) {
  const q = d.quota || {}, caps = (coding && d.code.caps) || q.caps || {}, a = d.auto_extend || S.auto;
  const rows = d.participants.map((p) => {
    const pct = q.mode === "percent" && q.start && p.ai in q.start && caps[p.ai]?.pct;
    return `<label>${esc((AIS[p.ai] || { name: p.ai }).name)} 再加 <span class="cap-in"><input data-ext="${p.ai}" data-kind="${pct ? "pct" : "tok"}" type="number" min="0" step="${pct ? 1 : 5000}" value="${!coding ? 0 : pct ? 5 : 30000}"><i>${pct ? "%" : "tokens"}</i></span></label>`;
  }).join(""), solo = coding && d.participants.filter((p) => !isOut(d, p.ai)).length < 2;
  return `<div class="card surface extend-card"><h3>${coding ? "要讓 AI 接著做完嗎？" : "還沒滿意？繼續討論"}</h3>
    <p class="desc">${d.final?.reason || d.limit_reason ? `停下原因：${esc(plain(d.final?.reason || d.limit_reason)).replace(/。$/, "")}。` : ""}從中斷的地方接著做，不用重來。填 0 代表那個 AI 不加${coding ? "" : "，沿用原本剩下的額度"}。${!coding && Object.keys(d.left || {}).length ? `<br>${esc(Object.keys(d.left).map((a) => (AIS[a] || { name: a }).name).join("、"))} 已退出：有加額度就會回到討論，填 0 就繼續不參加。` : ""}</p>
    <div class="${capGrid(d.participants.length + !solo)}">${rows}<label${solo ? ' class="hidden"' : ""}>${coding ? (d.code.doc ? "再審稿幾輪" : "再審查幾輪") : "再討論幾輪"}（上限 ${coding ? 4 : 8}${coding && d.code.doc ? "，0 = 不審稿" : ""}） <input id="extRounds" type="number" min="${coding && d.code.doc ? 0 : 1}" max="${coding ? 4 : 8}" value="${coding ? 1 : 2}"></label></div>
    <label class="switch" title="之後再到上限時自動續加（額度只剩 2% 時一定會停）"><input type="checkbox" id="extAuto" ${a.on ? "checked" : ""}><span></span>之後到上限也自動續加（最多 ${S.auto.max} 次）</label>
    ${coding ? "" : `<textarea data-keep="extText" id="extText" rows="2" maxlength="5000" placeholder="還想問什麼、補充什麼？AI 會先看這裡再接著討論（可不填）"></textarea><div class="attach-list hidden" id="cardFiles"></div>`}
    <div class="row end">${coding ? "" : cardPlus() + dropBtn(d, d.limit_ai)}<button class="btn primary" id="extendBtn">${coding ? "加額度，接著做" : "繼續討論"}</button></div></div>`;
}
// AI 判斷不需要寫程式：卡片收起來，只留一個「還是要寫程式」的按鈕
function noCodeCard() {
  return `<div class="nocode surface"><span>AI 們判斷這個問題<b>不需要寫程式</b>，上面的答案就是結論。</span><button class="btn ghost tiny" id="forceCodeBtn">還是要寫程式</button></div>`;
}
// 兩格和四格排成兩欄，其他三欄：不會空一大塊或最後一排只剩一格
const capGrid = (n) => `code-form${n === 2 || n === 4 ? " two" : ""}`;
// 每個 AI 這次的上限（寫程式、做文件各自一組，可以改）
const pctOf = (d, ai) => d.quota?.mode === "percent" && d.quota.start && ai in d.quota.start && d.quota.caps?.[ai]?.pct;   // 查不到 % 的 AI 用 tokens 算
const capInputs = (d, key) => d.participants.map((p) => {
  const u = pctOf(d, p.ai) ? "pct" : "tok", left = fiveOf(p.ai)?.left ?? leftOf(p.ai);
  return `<label>${esc((AIS[p.ai] || { name: p.ai }).name)} 上限${u === "pct" && left !== undefined ? `（剩 ${left}%）` : ""}<span class="cap-in"><input data-keep="${key}-${u}-${p.ai}" data-${key}="${p.ai}" data-kind="${u}" type="number" min="${u === "pct" ? 1 : 10000}" step="${u === "pct" ? 1 : 10000}" value="${codeCapOf(p.ai)[u]}"><i>${u === "pct" ? "%" : "tokens"}</i></span></label>`; }).join("");
const capValues = (key) => Object.fromEntries([...document.querySelectorAll(`[data-${key}]`)].map((el) => [el.dataset[key], { [el.dataset.kind]: +(el.value || el.defaultValue) }]));   // 清空 = 用原本填好的數字
// 以前收集過資料（同一個資料夾，或附加的「以前的討論」）：問一次要不要沿用
const askReuse = (send) => send().catch((e) => { if (e.code !== "reuse") throw e; return send(confirm(`${e.message}\n\n按「確定」沿用，只再查缺的和有疑問的（省額度）；\n按「取消」全部重新查（遊戲改版、資料可能過時的時候選這個）。`)); });
function codeStartCard(d) {
  const c = S.config, need = d.needs_code === true;
  return `<div class="card surface ${need ? "need-code" : ""}">${need ? `<div class="need-badge">AI 們判斷這個問題需要寫程式，選好資料夾就能開始</div>` : ""}<h3>${need ? "進入寫程式階段" : "要讓 AI 們一起把它寫出來嗎？"}</h3><p class="desc">一位 AI 負責寫程式，其他 AI 審查程式碼並要求修正，直到審查通過或達到上限。完成後你可以再提出修正意見。</p>
    <div class="row"><button class="btn ghost" id="codeFolderBtn">${ic("folder")}${d.folder ? "更換" : "選擇"}專案資料夾</button><span class="folder" id="codeFolder" data-folder="${esc(d.folder)}">${esc(d.folder || "尚未選擇（可選空資料夾建立新專案）")}</span></div>
    <div class="code-form two">
      <label>誰來寫程式 <select id="codeWriter">${d.participants.map((p) => `<option value="${p.ai}" ${p.ai === "claude" ? "selected" : ""}>${esc(label(d, p.ai))}</option>`).join("")}</select></label>
      <label>審查最多幾輪（上限 4） <input id="codeRounds" type="number" min="1" max="4" value="${c.review_rounds}"></label>
    </div>
    <b>寫程式上限</b><p class="desc">每個 AI 這次最多能用掉多少額度，到了就停。跟討論分開算，已照主畫面設定填好，可以改。</p>
    <div class="${capGrid(d.participants.length)}">${capInputs(d, "ccap")}</div>
    <div class="warnbox">AI 會<b>直接修改</b>你選的資料夾中的檔案（不會執行任何指令）。開始前會自動備份文字檔，之後可一鍵還原。建議專案先用 Git 保存一次。<br>Claude 寫程式會直接編輯檔案；其他 AI 則輸出完整檔案內容，由 App 寫入。</div>
    <div class="row end"><button class="btn primary big" id="codeStartBtn">開始一起寫程式</button></div></div>`;
}
// 把結論做成簡報 / Word：選格式和分工，沒有工作的 AI 負責審稿
function docStartCard(d) {
  return `<div class="card surface"><h3>要把結論做成簡報、Word 或 Excel 嗎？</h3><p class="desc">AI 們分工製作：簡報先寫文案、再排版和畫圖；Word 是一般文件，只寫文案和畫圖；Excel 由做表格的人負責，會用公式計算。最後互相審稿、該誰改就誰改。成品都可以直接編輯。</p>
    <div class="row doc-kinds"><label class="switch"><input type="checkbox" data-keep="pptx" data-dkind="pptx" checked><span></span>簡報（PPT）</label><label class="switch"><input type="checkbox" data-keep="docx" data-dkind="docx" checked><span></span>Word</label><label class="switch"><input type="checkbox" data-keep="xlsx" data-dkind="xlsx"><span></span>Excel</label></div>
    <div class="row doc-kinds" id="docPages"></div>
    <p class="desc">分工：每份工作最多選兩個 AI 分著做（Excel 表格只能一個），不選就自動分配。</p><div class="picks" id="docPicks"></div>
    <div class="code-form"><label>審稿最多幾輪（上限 4，0 = 不審稿） <input id="docRounds" data-keep="docRounds" type="number" min="0" max="4" value="1"></label></div>
    <b>做文件上限</b><p class="desc">每個 AI 這次最多能用掉多少額度，到了就停。跟討論、寫程式分開算，已照主畫面設定填好，可以改。</p>
    <div class="${capGrid(d.participants.length)}">${capInputs(d, "dcap")}</div>
    <p class="desc">圖片是 AI 畫的圖表和示意圖，不是照片。</p>
    <div class="row end"><button class="btn primary big" id="docStartBtn">開始製作</button></div></div>`;
}
function drawStartCard(d) {
  return `<div class="card surface"><h3>要照這個結論畫成圖嗎？</h3><p class="desc">每個 AI 各畫一張，不看是誰畫的投票選最好的，平手就給你選。畫的是插畫，不是照片。額度用主畫面設定的「寫程式、文件上限」。</p>
    <div class="row end"><button class="btn primary big" id="drawStartBtn">開始畫圖</button></div></div>`;
}
// 畫好的圖：當選的排前面；平手時由使用者選
function drawDoneCard(d) {
  const c = d.code, w = c.doc.draw, votes = w.votes.at(-1) || [], two = w.pics.length > 1;
  const t = { drawn: "畫好了", tie: "投票平手，請你選一張", limit: "額度到上限，先停在這裡", stopped: "已停止", error: "發生錯誤" }[c.status] || "完成";
  const pics = w.pics.map((p, i) => ({ ...p, i })).sort((a, b) => (b.i === w.win) - (a.i === w.win) || w.run.includes(b.i) - w.run.includes(a.i)).map((p) => {
    const who = (AIS[p.ai] || LEGACY[p.ai] || { name: p.ai }).name, n = votes.filter((v) => v.pick === p.i).length;
    return `<figure><img data-pic="${esc(p.name)}" alt="${esc(who)} 畫的圖"><figcaption><b>${esc(who)} 畫的</b>${two && votes.length ? `<span class="tag">${w.run.includes(p.i) || n ? `${n} 票` : "落選"}</span>` : ""}${two && p.i === w.win ? `<span class="tag ok">當選</span>` : ""}${two && p.i !== w.win ? `<button class="btn ${c.status === "tie" && w.run.includes(p.i) ? "primary" : "ghost"} tiny" data-pickpic="${p.i}">${w.win === null ? "選這張" : "改選這張"}</button>` : ""}<button class="btn ghost tiny" data-dopen="${esc(p.name)}">打開</button></figcaption></figure>`; }).join("");
  return `<div class="card surface end-card"><h3>${t}</h3><p class="desc">用了 ${fmt(c.used)} tokens。資料夾裡還有可以放大不會糊的 SVG 檔。</p>
    ${pics ? `<div class="pics">${pics}</div>` : ""}
    ${c.status === "tie" ? votes.map((v) => `<p class="desc"><b>${esc(AIS[v.ai]?.name || v.ai)}</b> 選 ${esc(AIS[w.pics[v.pick].ai]?.name || w.pics[v.pick].ai)} 畫的：${esc(v.why)}</p>`).join("") : ""}
    <div class="row doc-files"><button class="btn ghost" data-dopen="">${ic("folder")}打開資料夾</button>${c.status === "stopped" ? `<button class="btn ghost" id="resumeBtn">繼續製作</button>` : ""}</div>
    <textarea data-keep="fb" id="fbText" rows="3" placeholder="還想改什麼？例如：天空改成黃昏、主角放大一點、拿掉文字…"></textarea>
    <p class="desc">${two && w.win === null ? "還沒選就送出的話，平手的都會改，再投一次票。" : "只會改選中的那張，"}${two && w.win === null ? "" : "改之前的圖會留在資料夾裡。"}</p>
    <div class="attach-list hidden" id="cardFiles"></div>
    <div class="row end">${cardPlus()}<button class="btn primary" id="fbBtn">送出修正意見</button></div></div>`;
}
const PICS = {};   // 圖不會改內容（每畫一次就是新的檔名），讀過就不用再讀
async function showPic(id, img) {
  const key = `${id}/${img.dataset.pic}`;
  try { img.src = PICS[key] ??= (await api(`/api/pic?id=${id}&name=${encodeURIComponent(img.dataset.pic)}`)).data; }
  catch (e) { img.alt = "讀不到這張圖（檔案可能被移動或刪除）"; }
}
function docDoneCard(d) {
  const c = d.code, t = { approved: "做好了，審稿通過", fixed: "做好了，最後一次意見也改了（沒有再審）", unread: "做好了（沒有審稿，請自己檢查）", solo: "做好了（只有一個 AI，沒有別人審稿）", limit: d.limit_reason ? "額度到上限，先停在這裡" : "做好了，但審稿沒有結論", stopped: "已停止", error: "發生錯誤" }[c.status] || "完成";
  return `<div class="card surface end-card"><h3>${t}</h3><p class="desc">存在：${esc(c.folder)}　·　用了 ${fmt(c.used)} tokens</p>
    ${c.doc.undrawn?.length ? `<p class="desc mid-t">第 ${c.doc.undrawn.join("、")} 頁的圖還沒畫好，先用沒有圖的版面。想補的話，在下面寫「補上第 ${c.doc.undrawn.join("、")} 頁的圖，其他頁不要改」。</p>` : ""}
    <div class="row doc-files">${c.doc.files.map((f) => `<button class="btn primary" data-dopen="${esc(f)}">打開 ${esc(f)}</button>`).join("")}<button class="btn ghost" data-dopen="">${ic("folder")}打開資料夾</button>${c.status === "stopped" ? `<button class="btn ghost" id="resumeBtn">繼續製作</button>` : ""}</div>
    <textarea data-keep="fb" id="fbText" rows="3" placeholder="還想改什麼？例如：${c.doc.kinds.includes("pptx") ? "第 3 頁文字太多、換成藍色系、加一張流程圖" : c.doc.kinds.includes("docx") ? "第二段寫詳細一點、標題改成綠色、加一張流程圖" : "加一欄小計、多一張總表"}…"></textarea>
    <p class="desc">你自己改過或正在開著的檔案不會被蓋掉，新版會另存一份。</p>
    <label class="switch"><input type="checkbox" data-keep="fbRedo" id="fbRedo"><span></span>整份重做</label><p class="desc">不沿用這一份，從頭重寫、重新排版，會先檢查有沒有重複。用的額度跟第一次差不多，現在的檔案會留著。</p>
    <div class="attach-list hidden" id="cardFiles"></div>
    <div class="row end">${cardPlus()}<button class="btn primary" id="fbBtn">送出修正意見</button></div></div>`;
}
// 停止 / 暫停之後：重新讀取檔案 → 繼續寫程式（資料夾被移走時改成重新選擇資料夾）
// 資料夾搬走或改名：不管在哪個階段都能指到新的位置
const goneBox = (d) => `<div class="card surface"><h3>找不到這場用的資料夾</h3><p class="desc">${esc(d.gone)}<br>可能被搬走、改名或刪除了。告訴 App 它現在在哪裡，就能接著用；其他指向同一個位置的紀錄也會一起改好。</p><div class="row end">${REMOTE() ? "<small>請在電腦上重新選擇</small>" : `<button class="btn primary" id="reloadPickBtn">重新選擇資料夾</button>`}</div></div>`;
function resumeBox(c) {
  const p = c.pause, missing = p?.reason === "missing";
  if (!["stopped", "paused", "error"].includes(c.status)) return "";
  if (c.status === "error" && !p) return "";   // 出錯：錯誤訊息下面已經有「重新讀取並繼續」
  return `<div class="resume-box ${p ? "warn" : ""}">
    ${p ? `<div class="rb-msg"><b>${esc(p.msg)}</b>${p.files?.length ? `<ul>${p.files.slice(0, 8).map((f) => `<li><code>${esc(f)}</code></li>`).join("")}${p.files.length > 8 ? `<li>…還有 ${p.files.length - 8} 個</li>` : ""}</ul>` : ""}
      <small>${missing ? "資料夾被移走了，App 不會在原位置重建它。請按上面的「重新選擇資料夾」；或把它移回原位，再按「重新讀取檔案」。" : "先按「重新讀取檔案」，AI 才看得到你改過的內容，再按「繼續寫程式」。"}</small></div>`
      : `<div class="rb-msg"><b>要接著寫嗎？</b></div>`}
    <div class="acts"><div><button class="btn ${p ? "primary" : "ghost"}" id="reloadBtn">重新讀取檔案</button><small>${p ? "" : "你自己改過檔案才要先按。"}不花 AI 額度</small></div>
      <div><button class="btn ${p ? "ghost" : "primary"}" id="resumeBtn" ${p ? "disabled title=\"請先重新讀取檔案\"" : ""}>繼續寫程式</button><small>從停下的地方接著做，會花 AI 額度</small></div></div></div>`;
}
// 修改現有的網站可能只動到 js 或資料：App 檢查時找得到網頁（site_missed 是清單），也要有「打開網站」
const hasSite = (c) => !c.self_dev && (Array.isArray(c.site_missed) || c.changed.some((f) => /\.html?$/i.test(f.path) && f.status !== "刪除"));
function codeDoneCard(d) {
  const c = d.code, over = "已經寫好的可以先打開看，但可能還沒做完，也還沒檢查完。";
  const [t, why] = { approved: c.unseen?.length ? ["寫好了，但有檔案沒檢查到", "其他 AI 同意了，但有檔案沒看完，請自己多看一眼。"] : ["寫好了，其他 AI 檢查通過", ""], solo: ["寫好了，但沒有別的 AI 檢查過", "這次只有一個 AI，請自己打開看看。"],
    limit: d.limit_reason ? ["額度用完，先停在這裡", over] : c.no_end ? ["寫好了，但檢查沒有結果", "檢查的 AI 沒有說通過或不通過，請自己打開看看。"] : ["寫好了，但檢查的 AI 還有意見", "檢查次數用完了，還沒改的地方寫在上面最後一則檢查裡。"],
    stopped: ["已停止", over], paused: [c.pause?.reason === "missing" ? "已暫停：找不到資料夾" : "已暫停：檔案有變動", ""], error: ["發生錯誤，沒有做完", ""] }[c.status] || ["完成", ""];
  const syn = c.syntax || [], plan = c.plan || [], you = plan.filter((x) => !x.done && x.you), rest = plan.filter((x) => x.done || !x.you);
  return `<div class="card surface end-card"><h3>${t}</h3><p class="desc">${why}</p>
    <div class="row doc-files">${hasSite(c) ? `<button class="btn primary" data-dopen="@site">打開網站</button>` : ""}<button class="btn ghost" data-dopen="">${ic("folder")}打開資料夾</button></div>
    ${resumeBox(c)}
    ${syn.length ? `<div class="warnbox">自動語法檢查還有 <b>${syn.length}</b> 個錯誤沒修好，檔案可能打不開或按了沒反應：${syn.slice(0, 3).map((e) => `<br><code>${esc(e.path)}</code> 第 ${esc(e.line)} 行：${esc(e.msg)}`).join("")}<br>可以在下面送出「修正語法錯誤」讓 AI 再修一次。</div>` : ""}
    ${you.length ? `<div class="warnbox"><b>有 ${you.length} 件事要請你自己確認</b><ul>${you.map((x) => `<li>${esc(x.text)}</li>`).join("")}</ul></div>` : ""}
    ${planBox({ plan: rest })}
    ${c.has_data ? `<div class="acts"><div><button class="btn ghost" id="redoBtn">重新整理資料</button><small>用已經查到的資料重新比對，不上網；有疑問的才請 AI 判斷，只花一點額度</small></div><div><button class="btn ghost" id="moreDataBtn">繼續查資料</button><small>請 AI 上網補還沒確認的，會花 AI 額度</small></div></div>` : ""}
    ${selfDevBox(c)}
    <label for="fbText"><b>還想修改什麼？</b></label><textarea data-keep="fb" id="fbText" rows="3" placeholder="例如：按鈕改成藍色、字放大一點、首頁加上搜尋。AI 會照著改，再檢查一次"></textarea>
    <div class="attach-list hidden" id="cardFiles"></div>
    <div class="row end">${cardPlus()}<button class="btn ghost" id="fbBtn">送出修正意見</button></div>
    <div class="row end-foot"><div><span>存在 ${esc(c.folder)}</span><span>改了 ${c.changed.length} 個檔案</span><span>用了 ${fmt(c.used)} tokens</span></div><button class="btn danger tiny" id="revertBtn" ${c.changed.length || c.writing ? "" : "disabled"}>還原所有變更</button></div></div>`;
}
function selfDevBox(c) {   // 開發者模式：AI 改的是 App 自己 → 顯示自動測試結果與「重新打包並重開」
  if (!c.self_dev) return "";
  const st = c.self_test;
  const res = !st ? "" : st.ok ? `<div class="okbox">自動測試通過：所有程式檔都能正常編譯、網頁語法正確。</div>`
    : `<div class="warnbox">自動測試發現 <b>${st.problems.length}</b> 個問題：${st.problems.slice(0, 5).map((p) => `<br><code>${esc(p)}</code>`).join("")}<br>建議先在下面請 AI 修好，或按「還原所有變更」。</div>`;
  return `<div class="dev-card">${res}<div class="row"><b>改的是 App 本身</b><small class="dim">要套用新版本：App 會先關掉，在背景重新打包，完成後自動重開（打包失敗會自動換回原本的版本）。</small>
    <button class="btn ${st?.ok ? "primary" : "ghost"} tiny" id="rebuildBtn" ${c.changed.length ? "" : "disabled"}>重新打包並重開</button></div></div>`;
}
async function rebuildApp(go = () => api("/api/dev/rebuild", {}), ask = "現在重新打包並重開 App？") {
  if (!S.config.dev) return toast("要先在設定裡開啟開發者模式", true);
  if (!confirm(ask + "\n\nApp 會先關掉，背景打包約 1～2 分鐘，完成後自動重開。\n打包失敗會自動換回原本的版本。")) return;
  try { await go(); document.body.innerHTML = `<div class="rebuild-screen"><b>正在重新打包…</b><p>App 會在打包完成後自動重新打開（約 1～2 分鐘）。這個視窗會自己關掉。</p></div>`; }
  catch (e) { toast(e.message, true); }
}
function bindCards(d) {
  const id = d.id, on = (k, fn) => { const el = $(k); if (el) el.onclick = fn; };
  on("cardPlus", () => openMenu($("cardPlus"), S.card)); renderSpot(S.card);
  if ($("cardFiles")) $("cardFiles").closest(".card").ondrop = onDrop(() => S.card);
  // 回答和修正意見：連同附加的檔案一起送出；失敗時選好的檔案留著
  const sendCard = async (act, body) => {
    if (S.reading) return toast("檔案還在讀取，請稍等一下再按", true);
    const t = S.card;
    try { await api(`/api/debate/${id}/${act}`, { ...body, files: sendable(t.files), folder: t.folder }); if (S.card === t) { S.card = newSpot("cardFiles"); S.answers = {}; } S.sig = ""; S.tickAt = 0; tick(); } catch (e) { toast(e.message, true); }
  };
  on("rebuildBtn", () => rebuildApp());
  on("rsiOpenBtn", () => { openSettings(); $(S.config.dev ? "rsiOut" : "devLocked").scrollIntoView({ block: "center" }); });
  on("rsiStopBtn", () => $("rsiStop").click());
  document.querySelectorAll("[data-opt]").forEach((b) => (b.onclick = () => {   // 複選：點一下選、再點一下取消
    const pick = (S.answers.pick = S.answers.pick || {}), cur = pick[b.dataset.q] || [], o = b.dataset.opt;
    pick[b.dataset.q] = cur.includes(o) ? cur.filter((x) => x !== o) : [...cur, o];
    const on_ = pick[b.dataset.q].includes(o); b.classList.toggle("sel", on_); b.setAttribute("aria-pressed", on_);
  }));
  on("answerBtn", () => { const q0 = d.q_from || 0; sendCard("answer", { answers: d.questions.slice(q0).map((_, k) => answerOf(d, q0 + k)) }); });
  on("skipBtn", () => sendCard("answer", { skip: true }));
  on("forceCodeBtn", () => { S.forceCode = { ...(S.forceCode || {}), [id]: true }; S.sig = ""; render(d); bindCards(d); });
  on("codeFolderBtn", async () => { const f = await pickFolder(); if (f) { $("codeFolder").textContent = f; $("codeFolder").dataset.folder = f; } });
  on("codeStartBtn", async () => {
    const folder = $("codeFolder").dataset.folder; if (!folder) return toast("請先選擇專案資料夾");
    if (!confirm(`AI 會修改這個資料夾中的檔案：\n${folder}\n\n（已自動備份，可一鍵還原）確定開始？`)) return;
    const body = { folder, writer: $("codeWriter").value, review_rounds: +$("codeRounds").value, caps: capValues("ccap") };
    const go = async (reload) => { await askReuse((reuse) => api(`/api/debate/${id}/code`, { ...body, reload, reuse })); S.sig = ""; S.tickAt = 0; tick(); };
    try { await go(false); }
    catch (e) {
      if (e.code !== "mismatch") return toast(e.message, true);
      // 附加檔跟資料夾裡的不一樣：先停下來，讓使用者決定要不要改用資料夾裡的最新版本
      const list = (e.files || []).map((f) => `・${f.name}（資料夾裡的 ${f.path}）`).join("\n");
      if (!confirm(`附加的檔案跟專案資料夾裡的版本不一樣，已先停止：\n${list}\n\n可能是附加之後又改過，或選錯資料夾。\n\n按「確定」重新讀取，改用資料夾裡目前的版本再開始寫程式；\n按「取消」先不開始（可以換資料夾）。`)) return toast("已取消，還沒開始寫程式");
      try { await go(true); } catch (e2) { toast(e2.message, true); }
    }
  });
  const picks = () => { const k = [...document.querySelectorAll("[data-dkind]:checked")].map((x) => x.dataset.dkind); $("docPages").innerHTML = pageInputs(k); bindPages(); jobPicks($("docPicks"), k, d.participants.map((p) => p.ai)); };   // 討論時退出的也能選：做文件的額度另外算
  if ($("docPicks")) { picks(); document.querySelectorAll("[data-dkind]").forEach((el) => (el.onchange = picks)); }
  on("docStartBtn", async () => {
    const kinds = [...document.querySelectorAll("[data-dkind]:checked")].map((x) => x.dataset.dkind); if (!kinds.length) return toast("請至少選一種：簡報、Word 或 Excel", true);
    const body = { kinds, rounds: +$("docRounds").value, roles: S.dir.roles, pages: S.dir.pages, caps: capValues("dcap") };
    $("docStartBtn").disabled = true;
    try { await api(`/api/debate/${id}/doc`, body); S.sig = ""; S.tickAt = 0; tick(); } catch (e) { toast(e.message, true); if ($("docStartBtn")) $("docStartBtn").disabled = false; }
  });
  on("drawStartBtn", async () => { $("drawStartBtn").disabled = true; try { await api(`/api/debate/${id}/doc`, { kinds: ["draw"], caps: d.draw_caps || makeCaps(d.participants.map((p) => p.ai)) }); S.sig = ""; S.tickAt = 0; tick(); } catch (e) { toast(e.message, true); if ($("drawStartBtn")) $("drawStartBtn").disabled = false; } });
  document.querySelectorAll("[data-pic]").forEach((img) => showPic(id, img));
  document.querySelectorAll("[data-pickpic]").forEach((b) => (b.onclick = async () => { b.disabled = true; try { await api(`/api/debate/${id}/pick`, { n: +b.dataset.pickpic }); S.sig = ""; S.tickAt = 0; tick(); } catch (e) { toast(e.message, true); b.disabled = false; } }));
  document.querySelectorAll("[data-dopen]").forEach((b) => (b.onclick = () => api(`/api/debate/${id}/open`, { name: b.dataset.dopen }).catch((e) => toast(e.message, true))));
  on("reloadBtn", async () => { try { await api(`/api/debate/${id}/reload`, {}); toast("已重新讀取"); S.sig = ""; S.tickAt = 0; tick(); } catch (e) { toast(e.message, true); } });
  on("reloadPickBtn", async () => {
    const f = await pickFolder(); if (!f) return;
    if (!confirm(`改用這個位置的資料夾？\n\n原本：${d.gone}\n現在：${f}\n\n（請確認是同一個資料夾搬過去的位置）`)) return;
    try { await api(`/api/debate/${id}/reload`, { folder: f }); toast("已改用新的位置"); S.sig = ""; S.tickAt = 0; tick(); } catch (e) { toast(e.message, true); }
  });
  on("dropBtn", async () => {
    $("dropBtn").disabled = true;
    try { await api(`/api/debate/${id}/drop`, { ai: $("dropBtn").dataset.ai }); toast("已退出，其他 AI 繼續…"); S.sig = ""; S.tickAt = 0; tick(); }
    catch (e) { toast(e.message, true); if ($("dropBtn")) $("dropBtn").disabled = false; }
  });
  on("retryBtn", async () => {
    $("retryBtn").disabled = true;
    try { await api(`/api/debate/${id}/retry`, {}); toast("已重新讀取，繼續執行…"); S.sig = ""; S.tickAt = 0; tick(); }
    catch (e) { toast(e.message, true); if ($("retryBtn")) $("retryBtn").disabled = false; }
  });
  on("resumeBtn", async () => { try { await api(`/api/debate/${id}/resume`, {}); toast(d.code?.doc ? "繼續製作…" : "繼續寫程式…"); S.sig = ""; S.tickAt = 0; tick(); } catch (e) { toast(e.message, true); } });
  on("extendBtn", async () => {
    if (S.reading) return toast("檔案還在讀取，請稍等一下再按", true);
    const btn = $("extendBtn"), was = btn.textContent, t = S.card; let fresh = {};
    if (d.quota?.mode === "percent") {   // 先查最新額度再核對：紀錄裡的是上次停下時的數字
      btn.disabled = true; btn.textContent = "查詢最新額度…";
      try { fresh = await api(`/api/debate/${id}/quota`, {}); } catch (e) { return toast(e.message, true); } finally { btn.disabled = false; btn.textContent = was; }
      if (!btn.isConnected) return;   // 等的時候已經切到別的畫面
    }
    const extra = Object.fromEntries([...document.querySelectorAll("[data-ext]")].map((el) => [el.dataset.ext, { [el.dataset.kind]: Math.max(0, +el.value || 0) }]));
    const auto = { ...S.auto, on: $("extAuto").checked };
    if (!confirm(extendSummary(d, extra, auto, fresh))) return;
    btn.disabled = true; btn.textContent = "啟動中…";
    try { await api(`/api/debate/${id}/extend`, { extra, rounds: +$("extRounds").value, auto, ...($("extText") ? { text: $("extText").value, files: sendable(t.files), folder: t.folder } : {}) }); if (S.card === t) S.card = newSpot("cardFiles"); toast("繼續中…"); S.sig = ""; S.tickAt = 0; tick(); }
    catch (e) { toast(e.message, true); btn.disabled = false; btn.textContent = was; }
  });
  on("redoBtn", async (e) => { e.target.disabled = true; try { await api(`/api/debate/${id}/redo-data`, {}); toast("正在重新整理資料…"); } catch (x) { toast(x.message, true); } S.sig = ""; S.tickAt = 0; tick(); });
  on("moreDataBtn", () => { $("fbText").value = "繼續查資料"; $("fbText").focus(); toast("已經幫你填好，按「送出修正意見」就會開始查"); });
  on("fbBtn", () => sendCard("feedback", { text: $("fbText").value, redo: !!$("fbRedo")?.checked }));
  on("revertBtn", async () => { if (!confirm("把專案還原到 AI 寫程式之前的狀態？")) return; try { await api(`/api/debate/${id}/revert`, {}); toast("還原完成，結果寫在最後一則訊息"); } catch (e) { toast(e.message, true); } S.sig = ""; S.tickAt = 0; tick(); });
}

// =============== 常駐規則檔（加入一次，每次提問都套用）===============
function rulesUI() {
  const r = S.config.rules?.[baseMode()] || {}, files = r.files || [], builtin = r.builtin || [];
  $("rulesFor").textContent = MODES[getRadio("mode")].rules;
  // 檔案清單預設收起來，按「已加入 N 個」才展開（會記住）；收著的時候也要看得到有檔案讀不到
  const open = P.get("rulesOpen", false), bad = files.filter((f) => !f.ok).length, cnt = $("rulesCount");
  cnt.innerHTML = `內建 ${builtin.length} 份${files.length ? `，已加入 ${files.length} 個` : ""}${bad ? ` <span class="rb-badn">${bad} 個讀不到</span>` : ""}${ic("chev")}`;
  cnt.setAttribute("aria-expanded", String(open)); cnt.title = open ? "收起規則清單" : "展開規則清單";
  $("rulesList").classList.toggle("hidden", !open);
  $("rulesList").innerHTML = builtin.map((b) => `<div class="rb-file"><span class="rb-fic">${ic("rules")}</span>
    <div class="rb-fmeta"><b>${esc(b.name)}</b><small>內建 · ${b.chars.toLocaleString()} 字</small></div>
    <button class="btn ghost tiny" type="button" data-bview="${esc(b.name)}">查看</button></div>`).join("") + files.map((f, i) => `<div class="rb-file${f.ok ? "" : " bad"}">
    <span class="rb-fic">${ic(f.ok ? "file" : "alert")}</span>
    <div class="rb-fmeta"><b>${esc(f.name)}</b><small title="${esc(f.path)}">${f.ok ? `${f.chars.toLocaleString()} 字 · ` : "找不到或讀不到檔案，不會套用 · "}${esc(f.path)}</small></div>
    ${f.ok ? `<button class="btn ghost tiny" type="button" data-rview="${i}">查看</button>` : ""}
    <button class="btn ghost tiny" type="button" data-rdel="${i}" title="只從清單移除，不會刪除檔案">移除</button></div>`).join("");
  $("rulesWarn").classList.toggle("hidden", !r.over);
  $("rulesWarn").textContent = r.over ? `規則合計超過 ${r.cap.toLocaleString()} 字，後面超出的部分 AI 看不到` : "";
  $("rulesList").querySelectorAll("[data-bview]").forEach((b) => (b.onclick = () => viewRule(b.dataset.bview)));
  $("rulesList").querySelectorAll("[data-rview]").forEach((b) => (b.onclick = () => viewRule(files[+b.dataset.rview].path)));
  $("rulesList").querySelectorAll("[data-rdel]").forEach((b) => (b.onclick = () => changeRules({ remove: files[+b.dataset.rdel].path })));
}
async function changeRules(body) {
  $("rulesPick").disabled = true;
  try {
    const mode = baseMode(), n = (S.config.rules?.[mode]?.files || []).length;
    S.config = { ...S.config, ...(await api("/api/rules", { ...body, mode })) }; rulesUI();
    const now = S.config.rules[mode].files.length;
    if (now > n) toast(`已加入「${MODES[mode].name}」的規則，之後每次都會遵守`);
    else if (now < n) toast("已從清單移除（檔案本身還在）");
  } catch (e) { toast(e.message, true); } finally { $("rulesPick").disabled = false; }
}
async function viewRule(path) {
  try {
    const r = await api("/api/rules/view", { path });
    $("rvName").textContent = r.name; $("rvPath").textContent = r.path;
    $("rvText").textContent = r.text + (r.truncated ? "\n\n…（檔案太長，AI 只看得到以上的部分）" : "");
    $("rulesModal").classList.remove("hidden"); $("rvText").scrollTop = 0;
  } catch (e) { toast(e.message, true); }
}
$("rulesPick").onclick = () => changeRules({});
$("rulesCount").onclick = () => { P.set("rulesOpen", !P.get("rulesOpen", false)); rulesUI(); };
$("rvClose").onclick = () => $("rulesModal").classList.add("hidden");
$("rulesModal").onclick = (e) => { if (e.target === $("rulesModal")) $("rvClose").click(); };
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { const m = [...document.querySelectorAll(".modal:not(.hidden)")].pop(); m?.querySelector("#rvClose,#closeSettings,#loginClose,[data-close]")?.click(); }
  if ((e.key === "Enter" || e.key === " ") && e.target.matches?.('[role="button"]:not(button)')) { e.preventDefault(); e.target.click(); }   // 長得像連結、其實是按鈕的
});

// =============== 開發者模式 ===============
function devUI() {
  const on = !!S.config.dev;
  $("devLocked").classList.toggle("hidden", on); $("devOn").classList.toggle("hidden", !on);
  $("devSrc").textContent = on ? (S.config.dev_source ? "App 的程式碼位置：" + S.config.dev_source : "找不到 App 的原始碼資料夾（要有 build.ps1），無法自我迭代") : "";
  $("rsiStart").disabled = $("devRebuild").disabled = !(on && S.config.dev_source);
  if (on) { $("rsiJump").checked = P.get("rsiJump", true); $("rsiTalk").checked = P.get("rsiTalk", false); rsiCaps(); rsiPoll(); }
}
const isSelfFolder = () => !!(S.folder && S.config.dev_source && S.folder.toLowerCase() === S.config.dev_source.toLowerCase());
async function refreshConfig() { try { const st = await api("/api/state?fast=1"); S.config = st.config; } catch { } }
async function devUnlock() {
  const pwd = $("devPwd").value; if (!pwd) return toast("請輸入開發者密碼", true);
  try { await api("/api/dev/unlock", { password: pwd }); $("devPwd").value = ""; await refreshConfig(); devUI(); toast("開發者模式已開啟"); }
  catch (e) { $("devPwd").value = ""; toast(e.message, true); }
}
$("devUnlock").onclick = devUnlock;
$("devPwd").addEventListener("keydown", (e) => { if (e.key === "Enter") devUnlock(); });
$("devLock").onclick = async () => { const src = S.config.dev_source; try { await api("/api/dev/unlock", { off: true }); } catch (e) { return toast("關閉失敗：" + e.message, true); } if (S.folder && S.folder === src) S.folder = ""; await refreshConfig(); devUI(); renderAttach(); toast("已關閉開發者模式"); };
// ---- RSI：AI 們一輪一輪改進 App 自己 ----
function rsiCard(d) {
  const r = S.rsi, now = r?.on && r.sid === d.id, log = r?.log?.find((x) => x.sid === d.id);
  return `<div class="card surface"><h3>${now ? `RSI 進行中${r.round ? `：第 ${r.round}/${r.rounds} 輪` : ""}` : log ? `RSI 第 ${log.n} 輪${log.skip ? "：不用改" : log.talk ? "：只討論，沒有寫程式" : log.dull ? "：沒有意義，沒有動手寫" : log.ok ? "：通過，還沒裝進 App 的話要按「安裝並重開」" : log.halt ? "：做到一半停下" : "：作廢"}` : "這是 RSI 的討論"}</h3>
    <p class="desc">${esc(now ? r.phase : log?.why || "改的是副本，不會直接影響這個 App。")}</p>
    <div class="row end">${REMOTE() ? "" : `<button class="btn ghost" id="rsiOpenBtn">看清單和結果</button>`}${now ? `<button class="btn danger" id="rsiStopBtn">停止 RSI</button>` : ""}</div></div>`;
}
async function rsiPoll() {
  clearTimeout(S.rsiT);
  let r; try { r = await api("/api/rsi"); } catch { S.rsiT = setTimeout(rsiPoll, 5000); return; }
  const was = S.rsi; S.rsi = r; rsiUI();
  const inSettings = !$("settingsModal").classList.contains("hidden");
  if (r.on && r.sid && r.sid !== was?.sid && S.rsiFollow) {   // 開始後自動跳到討論頁面，換下一輪也跟著換；使用者自己去看別的就不再跳
    if (inSettings || !was?.sid || S.current === was.sid) { $("settingsModal").classList.add("hidden"); openSession(r.sid); } else S.rsiFollow = false;
  } else if (S.current && S.current === r.sid && (was?.phase !== r.phase || was?.on !== r.on)) { S.sig = ""; S.tickAt = 0; tick(); }   // 討論和寫程式之間畫面不會自己更新
  if (was && (was.sid !== r.sid || was.on !== r.on)) loadHistory();
  if (was?.on && !r.on) { S.rsiFollow = false; toast(`RSI 結束：${r.end}`); }
  if (r.on) S.rsiT = setTimeout(rsiPoll, 2500);
}
// RSI 自己的額度上限：每個 AI 各一列，討論和寫程式分開設（跟主畫面的本場上限無關）
const rsiOn = (id) => P.get("rsi", {})[id]?.on ?? S.sel[id].on;   // 自己的開關；還沒動過就先跟主畫面一樣
const rsiAis = () => Object.keys(AIS).filter(rsiOn);
const rsiSet = (id, v) => P.set("rsi", { ...P.get("rsi", {}), [id]: { ...rsiCap(id), on: rsiOn(id), ...v } });
const rsiPct = (id) => S.config.cli?.[id]?.mode !== false;   // API key 模式查不到 %，用設定裡的 Token 數
const rsiCap = (id) => ({ pct: 5, code: S.config.code_quota_pct ?? 10, all: 30, role: S.sel[id].role, custom: S.sel[id].custom, ...(P.get("rsi", {})[id] || {}) });
const rsiN = () => Math.min(10, Math.max(1, Math.round(+$("rsiRounds").value) || 3));
const rsiAi = (id) => { const c = P.get("rsi", {})[id] || {}; return { model: c.model ?? S.info[id]?.model ?? "", effort: c.effort ?? S.config[id + "_effort"] ?? "" }; };   // 沒選過就跟主畫面一樣
function rsiInfo(id) {   // 只換「模型 + 思考」那一塊；正在選就等下次
  const el = document.querySelector(`[data-rinfo="${id}"]`), c = rsiAi(id); if (!el || el.querySelector("select:focus")) return;
  el.innerHTML = S.config.ready?.[id] && rsiPct(id) ? modelSelect(id, c.model, "r") + effortSelect(id, c.model, c.effort, "r") : "";
  const set = (v) => {
    const at = [...el.querySelectorAll("select")].indexOf(document.activeElement); if (at >= 0) document.activeElement.blur();
    rsiSet(id, { ...rsiAi(id), ...v }); rsiInfo(id); if (at >= 0) el.querySelectorAll("select")[at]?.focus({ preventScroll: true });   // 重畫後鍵盤位置留在原地
  };
  el.querySelectorAll("[data-rmodel]").forEach((x) => (x.onchange = () => set({ model: x.value, effort: nowModel(id, x.value)?.efforts?.includes(rsiAi(id).effort) ? rsiAi(id).effort : "" })));   // 新模型沒有這個強度：改回自動
  el.querySelectorAll("[data-reffort]").forEach((x) => (x.onchange = () => set({ effort: x.value })));
}
function rsiCaps() {
  const roles = { ...S.config.roles, custom: "自訂身份…" };
  $("rsiCaps").innerHTML = `<table class="rsi-caps"><thead><tr><th>參加的 AI</th><th>討論（每輪）</th><th>寫程式和審查（每輪）</th><th title="從按下開始到結束，這個 AI 最多用掉幾 %。用完就不再參加，剩不到 2 個 AI 就停下來">整次最多</th></tr></thead><tbody>${Object.keys(AIS).map((id) => { const c = rsiCap(id), on = rsiOn(id);
    return `<tr class="${on ? "" : "off"}"><td><label class="switch"><input type="checkbox" data-ron="${id}" ${on ? "checked" : ""} aria-label="${AIS[id].name} 參加 RSI"><span></span><b>${AIS[id].name}</b></label><small>${perOf(id)}額度${leftOf(id) === undefined ? "" : `，剩 ${fiveOf(id)?.left ?? leftOf(id)}%`}</small>${!on ? "" : `<select data-rrole="${id}" title="討論時的身份；寫程式時一樣是一個寫、其他的審查" aria-label="${AIS[id].name} 在 RSI 的身份">${Object.entries(roles).map(([k, v]) => `<option value="${k}" ${c.role === k ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>${c.role === "custom" ? `<input data-rcustom="${id}" maxlength="200" aria-label="${AIS[id].name} 在 RSI 的自訂身份" placeholder="例如：專找效能問題的工程師" value="${esc(c.custom)}">` : ""}<div data-rinfo="${id}"></div>`}</td>${rsiPct(id) ? ["pct", "code", "all"].map((k) => `<td><input type="number" min="1" max="100" data-rcap="${id}" data-k="${k}" value="${c[k]}" ${on ? "" : "disabled"} aria-label="${AIS[id].name} ${{ pct: "每輪討論", code: "每輪寫程式和審查", all: "整次" }[k]}上限"> %${k === "all" ? `<small data-rnote="${id}"></small>` : ""}</td>`).join("") : `<td>${fmt(S.config.token_budget)} tokens</td><td>${fmt(S.config.code_budget)} tokens</td><td></td>`}</tr>`; }).join("")}</tbody></table>`;
  $("rsiCaps").querySelectorAll("[data-rcap]").forEach((el) => (el.oninput = () => {
    const v = +el.value; if (!(v >= 1 && v <= 100)) return;
    rsiSet(el.dataset.rcap, { [el.dataset.k]: v }); rsiMaxUI();
  }));
  Object.keys(AIS).forEach(rsiInfo);
  $("rsiCaps").querySelectorAll("[data-rrole]").forEach((el) => (el.onchange = () => { rsiSet(el.dataset.rrole, { role: el.value }); rsiCaps(); $("rsiCaps").querySelector(`[data-rcustom="${el.dataset.rrole}"]`)?.focus(); }));
  $("rsiCaps").querySelectorAll("[data-rcustom]").forEach((el) => (el.oninput = () => rsiSet(el.dataset.rcustom, { custom: el.value })));
  $("rsiCaps").querySelectorAll("[data-ron]").forEach((el) => (el.onchange = () => { rsiSet(el.dataset.ron, { on: el.checked }); rsiCaps(); }));
  rsiMaxUI();
}
function rsiMaxUI() {   // 設得不合理時，在旁邊說明原因
  $("rsiCaps").querySelectorAll("[data-rnote]").forEach((el) => {
    const id = el.dataset.rnote, c = rsiCap(id), left = fiveOf(id)?.left ?? leftOf(id);
    el.textContent = !rsiOn(id) ? "" : Math.min(c.pct, $("rsiTalk").checked ? 100 : c.code, c.all) < 3 ? "太低，可能講一次就停" : c.all < c.pct + ($("rsiTalk").checked ? 0 : c.code) ? "不夠跑完一輪" : left !== undefined && c.all > left ? `帳號只剩 ${left}%` : "";
  });
}
// 可以拿來改進 App 的討論：已經有結論的（RSI 自己開的不列）
async function rsiSources() {
  const all = await api("/api/debates").catch(() => null); if (!all) return; const list = all.filter((d) => ["consensus", "limit", "deadlock", "stopped"].includes(d.status) && !/^(你們要改進的是|下面是使用者之前一場討論的結論，列了)「AI ?協作(?:討論室|競技場)」/.test(d.topic)), el = $("rsiSource"), was = el.value;
  el.innerHTML = `<option value="">請選一場討論</option>` + list.map((d) => `<option value="${esc(d.id)}">${esc(d.topic.replace(/\s+/g, " ").slice(0, 40))}（${new Date(d.created * 1000).toLocaleString([], { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" })}，${STATUS[d.status]}）</option>`).join("") + `<option value="auto">不用討論，讓 AI 自己找</option>`;
  if (was === "auto" || list.some((d) => d.id === was)) el.value = was;
  el.onchange = () => { $("rsiCheck").disabled = el.value === "auto"; rsiMaxUI(); }; el.onchange();
}
const ITEM = { fixed: ["已修好", "ok-t"], open: ["還沒修", "mid-t"], failed: ["沒修好", "low-t"], invalid: ["不用改", "dim"], unsure: ["無法確認", "mid-t"] };
function rsiItems(r) {   // 清單：什麼修完了、什麼還沒
  if (!r.items?.length) return "";
  const n = (k) => r.items.filter((x) => x.state === k).length;
  return `<p><b>${esc(r.source?.topic || "")}</b><br>${Object.entries(ITEM).filter(([k]) => n(k)).map(([k, [t]]) => `${t} ${n(k)}`).join("，")}</p><ul class="rsi-log">${r.items.map((x) => { const [t, c] = ITEM[x.state] || [x.state, ""];
    return `<li><b class="${c}">${t}${x.state === "fixed" && x.n && r.files.length ? "，還沒安裝" : ""}</b> ${esc(x.text)}${x.note ? `<small>${esc(x.note)}</small>` : ""}</li>`; }).join("")}</ul>`;
}
function rsiUI() {
  const r = S.rsi, done = r.log.filter((x) => !x.skip && !x.halt && !x.dull && !x.talk), ok = done.filter((x) => x.ok).length;
  $("rsiCheck").classList.toggle("hidden", r.on); if (!r.on) rsiSources();
  $("rsiStart").classList.toggle("hidden", r.on); $("rsiStop").classList.toggle("hidden", !r.on); $("rsiPause").classList.toggle("hidden", !r.on); $("rsiPause").textContent = r.paused ? "繼續" : "暫停";
  $("rsiOut").innerHTML = rsiItems(r) + (r.on ? `<p><b>${r.round ? `第 ${r.round}/${r.rounds} 輪` : "準備中"}</b>　${r.paused ? "暫停中，做完手上這一步就會停在這裡：" : ""}${esc(r.phase)}</p>` : r.end ? `<p>${done.length ? `<b>${ok} 輪通過，${done.length - ok} 輪作廢。</b>` : ""}停下原因：${esc(r.end)}</p>` : "") +
    (r.log.length ? `<ul class="rsi-log">${r.log.map((x) => `<li><b class="${x.ok ? "ok-t" : "low-t"}">第 ${x.n} 輪${x.skip ? "不用改" : x.talk ? "只討論" : x.dull ? "沒有意義，跳過" : x.ok ? "通過" : x.halt ? "中斷" : "作廢"}</b> ${x.gain ? `<b>${esc(x.gain)}</b><br>` : ""}${esc(x.what)}${x.why ? `<small>${esc(x.why)}</small>` : ""}<button class="link-btn" type="button" data-rsid="${esc(x.sid)}">看過程</button></li>`).join("")}</ul>` : "") +
    (r.on ? `<p>${Object.entries(r.totals || {}).map(([a, t]) => `${AIS[a]?.name || a} 已用 ${r.used?.[a] || 0}% / ${t}% <button class="btn ghost tiny" type="button" data-radd="${a}" aria-label="調整 ${AIS[a]?.name || a} 的 RSI 額度">調整額度</button>`).join("　")}</p>` : Object.keys(r.used || {}).length ? `<p>這次已用：${Object.entries(r.used).map(([a, u]) => `${AIS[a]?.name || a} ${u}% / ${r.totals?.[a] ?? 100}%`).join("，")}</p>` : "") +
    (!r.on && r.files.length ? `<div class="rsi-pick"><b>通過測試、還沒安裝${r.steps.length > 1 ? "：勾選要安裝的" : ""}</b>${r.steps.map((x) => `<label class="check"><input type="checkbox" data-step="${x.id}" checked><span>${x.id}. ${esc(x.gain || x.what)}<small>${x.files.map(esc).join("、")}</small></span></label>`).join("") || `<small class="dim">${r.files.map(esc).join("、")}</small>`}<div class="row end"><button class="btn ghost tiny" id="rsiDrop" type="button">全部捨棄</button><button class="btn primary tiny" id="rsiApply" type="button">安裝並重開</button></div></div>` : "");
  $("rsiOut").querySelectorAll("[data-rsid]").forEach((b) => (b.onclick = () => { $("settingsModal").classList.add("hidden"); openSession(b.dataset.rsid); }));
  $("rsiOut").querySelectorAll("[data-radd]").forEach((b) => (b.onclick = async () => {
    const ai = b.dataset.radd, used = r.used?.[ai] || 0, now = r.totals[ai], v = prompt(`${AIS[ai]?.name || ai} 這次 RSI 整次最多要改成多少 %？\n\n現在 ${now}%，已用 ${used}%。填高就是加，填低就是減，正在跑的那一場也會一起改。`, now); if (v === null) return;
    const by = capDiff(v, now, used); if (!by) return toast(+v > now ? `要填比已經用掉的 ${used}% 高` : "上限沒有改變", true);
    b.disabled = true; if (by > 0) toast("正在加額度，要先查剩餘額度…");
    try { await api("/api/rsi", { act: "add", ai, pct: by }); toast(`已${by < 0 ? "降低" : "提高"} ${AIS[ai]?.name || ai} 的額度上限`); } catch (e) { toast(e.message, true); } rsiPoll();
  }));
  if ($("rsiDrop")) $("rsiDrop").onclick = async () => { if (!confirm("捨棄全部通過測試、還沒安裝的改進？\n\n這個 App 不會有任何改變，但要再修一次就得重新花額度。")) return; try { await api("/api/rsi", { act: "discard" }); } catch (e) { toast(e.message, true); } rsiPoll(); };
  if ($("rsiApply")) $("rsiApply").onclick = () => {
    const picks = [...$("rsiOut").querySelectorAll("[data-step]:checked")].map((x) => +x.dataset.step), all = picks.length === r.steps.length;
    if (!all && !picks.length) return toast("請至少勾選一項要安裝的改進", true);
    rebuildApp(() => { const p = api("/api/rsi", { act: "apply", picks: r.steps.length ? picks : null }); if (!all) setTimeout(rsiPoll, 500); return p; },
      all ? `安裝${r.steps.length > 1 ? `全部 ${r.steps.length} 項` : ""}通過測試的改進？\n\n會修改：${r.files.join("、")}\n原本的程式碼會先備份。` : `安裝勾選的 ${picks.length} 項？沒勾的 ${r.steps.length - picks.length} 項裝完就會捨棄。\n\n這個組合還沒測過，會先跑一次自動測試（約 1～2 分鐘，不花 AI 額度），通過才安裝。原本的程式碼會先備份。`);
  };
}
$("rsiStart").onclick = () => rsiGo(rsiN());
$("rsiCheck").onclick = () => rsiGo(0);
$("rsiTalk").onchange = () => { P.set("rsiTalk", $("rsiTalk").checked); rsiMaxUI(); };
$("rsiJump").onchange = () => {
  P.set("rsiJump", S.rsiFollow = $("rsiJump").checked);
  if (S.rsiFollow && S.rsi?.on && S.rsi.sid) { $("settingsModal").classList.add("hidden"); openSession(S.rsi.sid); }   // 執行到一半打開：馬上切過去
};
async function rsiGo(n) {
  const talk = $("rsiTalk").checked, on = rsiAis(), pick = $("rsiSource").value, src = pick === "auto" ? "" : pick, title = $("rsiSource").selectedOptions[0]?.textContent;
  if (!pick) return toast("請先選一場要處理的討論", true);
  if (on.length < 2) return toast("RSI 至少要打開 2 個 AI：一個寫，其他的審查", true);
  const cost = on.map((id) => { const c = rsiCap(id); return `・${AIS[id].name}：` + (rsiPct(id) ? `整次最多 ${c.all}%` + (n ? `（每輪討論 ${c.pct}%${talk ? "" : `，寫程式和審查 ${c.code}%`}）` : `（清點最多 ${Math.min(c.pct, c.all)}%）`) : `討論 ${fmt(S.config.token_budget)}${n && !talk ? `，寫程式和審查 ${fmt(S.config.code_budget)}` : ""} tokens`); }).join("\n");
  if (!confirm(`${n ? `開始 RSI，最多 ${n} 輪${talk ? "，只討論、不寫程式" : ""}？` : "只清點，不改程式？"}${src ? `\n\n會先對照現在的程式，清點這場討論列的問題：\n${title}${n ? `\n再一輪${talk ? "討論" : "修"}一項還沒修的。清點也會用掉一次討論的額度。` : ""}` : ""}\n\n每個 AI 的上限（最後一次發言可能稍微超過）：\n${cost || "（還沒選 AI）"}${n && !talk ? "\n\n會在這台電腦跑自動測試，也就是執行 AI 改過的程式，用的是獨立的測試資料。" : ""}${S.rsi?.files?.length ? "\n\n上次通過、還沒安裝的改進會留著，從那個版本接著做。" : ""}`)) return;
  $("rsiStart").disabled = true; S.rsiFollow = $("rsiJump").checked;
  try { await api("/api/rsi", { act: "start", talk, rounds: n, source: src, focus: $("rsiFocus").value, quota_mode: "percent", code_caps: Object.fromEntries(on.map((id) => [id, { pct: rsiCap(id).code }])), totals: Object.fromEntries(on.map((id) => [id, rsiCap(id).all])), participants: on.map((id) => ({ ai: id, role: rsiCap(id).role, custom: rsiCap(id).custom, model: rsiCap(id).model, effort: rsiCap(id).effort, cap_pct: rsiCap(id).pct })) }); toast((n && talk ? "開始討論" : n ? "先跑一次自動測試（約 3 分鐘，不花 AI 額度）" : "開始清點") + (S.rsiFollow ? "，接著會自動跳到討論畫面" : "，進度看這裡")); } catch (e) { S.rsiFollow = false; toast(e.message, true); }
  $("rsiStart").disabled = false; rsiPoll();
}
$("rsiPause").onclick = async () => { try { await api("/api/rsi", { act: "pause", on: !S.rsi?.paused }); } catch (e) { toast(e.message, true); } rsiPoll(); };
$("rsiStop").onclick = async () => { try { await api("/api/rsi", { act: "stop" }); toast("正在停止，討論中的話要等目前的 AI 說完"); } catch (e) { toast("停止失敗：" + e.message, true); } };
$("devRebuild").onclick = () => rebuildApp();

// =============== 設定 ===============
function openSettings() {
  const c = S.config;
  devUI();
  for (const a of ["gpt", "gemini"]) { const k = $(a === "gpt" ? "sGptKey" : "sGeminiKey"); k.value = ""; k.placeholder = c[`${a}_api_key_set`] ? "已設定（留空則不變）" : "貼上 API key"; }
  $("sGptUrl").value = c.gpt_base_url; $("sGptModel").value = c.gpt_model;
  $("sGeminiUrl").value = c.gemini_base_url; $("sGeminiModel").value = c.gemini_model;
  $("sClaudePath").value = c.claude_path;
  for (const a of Object.keys(AIS)) if ($("t_" + a)) $("t_" + a).textContent = "";
  setRadio("gptAuth", c.gpt_auth || "cli"); setRadio("gemAuth", c.gemini_auth === "key" ? "key" : "cli");
  authStatus();
  $("sWords").value = c.reply_words;
  $("sReview").value = c.review_rounds;
  
  $("sTools").checked = c.claude_tools_first_turn; $("sSynth").checked = c.final_synthesis;
  $("settingsModal").classList.remove("hidden"); $("settingsModal").focus({ preventScroll: true });
  if (REMOTE()) phoneVer(); else phonePoll();
}
/** 手機的設定頁：這支手機裝的版本、電腦上附的最新版本。 */
function phoneVer(ua = navigator.userAgent) {
  const m = ua.match(/AIDiscuss\/([\d.]+) \((\d+)\)/), old = !m || +m[2] < S.config.apk;   // 1.8 以前的手機版不會說自己是哪一版
  $("phoneVer").innerHTML = `手機版最新版本：<b>v${esc(S.config.apk_name)}</b><br>這支手機：${m ? "v" + esc(m[1]) : "v1.8 或更舊"}${old ? "，可以更新" : "，已經是最新版"}`;
  $("phoneUpdate").classList.toggle("hidden", !old);
}
// =============== 手機連線（只在電腦上設定）===============
const ago = (t) => { const m = Math.floor((Date.now() / 1000 - t) / 60); return m < 1 ? "剛剛" : m < 60 ? `${m} 分鐘前` : `${Math.floor(m / 60)} 小時前`; };
// QR 碼（只做 3～6 版、容錯 L、固定用第 0 種遮罩）：放得下 134 個字元，手機連線的網址用得到的長度。回傳 SVG，太長就回傳空字串
function qrSvg(text) {
  const b = [...new TextEncoder().encode(text)], v = [[3, 55, 15, 1], [4, 80, 20, 1], [5, 108, 26, 1], [6, 136, 18, 2]].find((x) => b.length + 2 <= x[1]);
  if (!v) return "";
  const [ver, cap, ec, blocks] = v, n = ver * 4 + 17, data = [], exp = [], log = [];
  let last = 4; for (const x of [b.length, ...b]) { data.push((last & 15) << 4 | x >> 4); last = x; }
  data.push((last & 15) << 4); for (let k = 0; data.length < cap; k++) data.push(k % 2 ? 0x11 : 0xEC);
  for (let k = 0, x = 1; k < 255; k++) { exp[k] = x; log[x] = k; x = x << 1 ^ (x > 127 ? 0x11D : 0); }
  const mul = (x, y) => (x && y ? exp[(log[x] + log[y]) % 255] : 0);
  let gen = [1]; for (let k = 0; k < ec; k++) gen = [...gen, 0].map((x, q) => x ^ mul(gen[q - 1] || 0, exp[k]));
  const parts = [...Array(blocks)].map((_, k) => data.slice(k * cap / blocks, (k + 1) * cap / blocks));
  const fix = parts.map((d) => { const m = [...d, ...Array(ec).fill(0)]; d.forEach((_, k) => { const f = m[k]; gen.forEach((g, q) => { m[k + q] ^= mul(g, f); }); }); return m.slice(-ec); });
  const all = [...parts[0].keys()].flatMap((k) => parts.map((d) => d[k])).concat([...fix[0].keys()].flatMap((k) => fix.map((d) => d[k])));
  const g = [...Array(n)].map(() => Array(n).fill(null)), put = (y, x, on) => { if (g[y]?.[x] !== undefined) g[y][x] = on ? 1 : 0; };
  for (const [cy, cx] of [[3, 3], [3, n - 4], [n - 4, 3]]) for (let y = -4; y < 5; y++) for (let x = -4; x < 5; x++) { const d = Math.max(Math.abs(y), Math.abs(x)); put(cy + y, cx + x, d !== 2 && d !== 4); }
  for (let y = -2; y < 3; y++) for (let x = -2; x < 3; x++) put(n - 7 + y, n - 7 + x, Math.max(Math.abs(y), Math.abs(x)) !== 1);
  for (let k = 8; k < n - 8; k++) { put(6, k, k % 2 === 0); put(k, 6, k % 2 === 0); }
  const f = "111011111000100"; for (let k = 0; k < 15; k++) { const on = f[k] === "1"; put(8, k < 6 ? k : k < 8 ? k + 1 : n - 15 + k, on); put(k < 7 ? n - 1 - k : k < 9 ? 15 - k : 14 - k, 8, on); }
  put(8, n - 8, f[7] === "1"); put(n - 8, 8, true);
  let at = 0; for (let x = n - 1, up = true; x > 0; x -= 2, up = !up) { if (x === 6) x--; for (let k = 0; k < n; k++) for (const c of [x, x - 1]) { const y = up ? n - 1 - k : k; if (g[y][c] === null) { g[y][c] = (all[at >> 3] >> (7 - at % 8) & 1) ^ ((y + c) % 2 === 0 ? 1 : 0); at++; } } }
  return `<svg class="qr" viewBox="-4 -4 ${n + 8} ${n + 8}" role="img" aria-label="手機連線用的 QR 碼"><path fill="#fff" d="M-4-4h${n + 8}v${n + 8}h-${n + 8}z"/><path fill="#000" d="${g.flatMap((r, y) => r.map((on, x) => (on ? `M${x} ${y}h1v1h-1z` : ""))).join("")}"/></svg>`;
}
function phoneUI(p) {
  $("phoneOn").checked = p.on;
  const far = p.code && !p.near && !S.phoneSkip;   // 手機還沒加入 Tailscale：這時掃配對的 QR 只會打不開
  const qr = far ? qrSvg("https://play.google.com/store/apps/details?id=com.tailscale.ipn") : p.code ? qrSvg(`https://${p.host}:8443/pair.html#${p.code}`) : "";
  const html = !p.on ? `<small class="dim">關著的時候，外面完全連不進來。</small>` : (p.state !== "ready"
    ? `<p class="${["starting", "off"].includes(p.state) ? "dim" : "warn-line"}">${esc(p.note || "正在接上 Tailscale…")}</p>${p.url ? `<button class="btn primary tiny" type="button" data-open="${esc(p.url)}">${p.state === "missing" ? "打開官方下載頁" : "打開 Tailscale 網頁"}</button>` : ""}<small class="dim">弄好之後，這裡會自己出現給手機掃的 QR 碼。</small>`
    : !p.code ? `<button class="btn primary tiny" type="button" id="phoneCode">配對新手機</button>`
      : far ? `<div class="phone-pair">${qr}<div><p class="warn-line">還沒看到你的手機連上 Tailscale，先做這一步。</p><ol><li>用手機的相機掃這個 QR 碼，安裝 Tailscale。裝過的話直接打開它。</li><li>登入跟這台電腦一樣的帳號${p.who ? `：<b>${esc(p.who)}</b>` : "。"}</li><li>打開 Tailscale 裡的連線開關。</li></ol><small class="dim">連上後，這裡會自己換成配對用的 QR 碼。<button class="link-btn link" type="button" id="phoneSkip">已經連上了，直接配對</button></small></div></div>`
      : `<div class="phone-pair">${qr}<div><ol><li>手機的 Tailscale 要保持連線。</li><li>${qr ? "已經裝了手機版：在手機版裡按「掃描 QR 碼」，掃這個就好。</li><li>還沒裝：用手機的相機掃這個 QR 碼" : `用手機打開 https://${esc(p.host)}:8443/pair.html#${p.code}`}，照畫面下載 App、按「打開 App 並配對」。</li></ol><small class="dim">不能掃的話，在手機 App 裡自己填：</small><b class="mono">${esc(p.host)}</b><b class="mono code">${p.code.slice(0, 4)} ${p.code.slice(4)}</b><small class="dim">只能用一次，還有 <span id="phoneLeft" aria-live="off"></span> <button class="link-btn link" type="button" id="phoneCode">換一組</button></small></div></div>`)
    + (p.phones.length ? `<ul class="phone-list">${p.phones.map((x) => `<li><span><b>${esc(x.name)}</b><small>${x.seen ? `${ago(x.seen)}連過` : "這次開 App 之後還沒連過"}</small></span><button class="btn ghost tiny" type="button" data-prm="${esc(x.id)}">移除</button></li>`).join("")}</ul>` : "")
    + `<small class="dim">電腦和這個 App 都要開著，手機才連得到；開著這個功能時，電腦閒置不會自動睡眠。主畫面的選項和設定，手機和電腦各記各的；歷史紀錄和對話是同一份。手機不能登入登出、刪除紀錄，或還原程式。手機掉了就按「移除」，馬上失效。</small>`;
  const tell = () => { if ($("phoneLeft")) $("phoneLeft").textContent = mmss(p.left); };   // 倒數只改這幾個字：整塊重畫的話，鍵盤選到的按鈕會跑掉
  if (html === S.phoneHtml) return tell(); S.phoneHtml = html; $("phoneOut").innerHTML = html; tell();
  if ($("phoneSkip")) $("phoneSkip").onclick = () => { S.phoneSkip = true; phoneUI(p); };
  if ($("phoneCode")) $("phoneCode").onclick = () => phoneAct({ act: "code" });
  $("phoneOut").querySelectorAll("[data-prm]").forEach((b) => (b.onclick = () => { if (confirm("移除這支手機？\n\n它馬上就不能再連進來，要用的話得重新配對。")) phoneAct({ act: "remove", id: b.dataset.prm }); }));
}
async function phoneAct(body) { try { phoneUI(await api("/api/phone", body)); } catch (e) { toast(e.message, true); } phonePoll(); }
$("phoneOn").onchange = () => phoneAct({ act: $("phoneOn").checked ? "on" : "off" });
$("phoneApk").onclick = () => phoneAct({ act: "apk" });
async function phonePoll() {
  clearTimeout(S.phoneT); if ($("settingsModal").classList.contains("hidden")) return;
  const p = await api("/api/phone").catch(() => null); if (p) phoneUI(p);
  clearTimeout(S.phoneT); if (!p || p.on) S.phoneT = setTimeout(phonePoll, 2000);
}
async function saveSettings(silent) {
  S.config = { ...S.config, ...(await api("/api/settings", {
    gpt_auth: getRadio("gptAuth"), gemini_auth: getRadio("gemAuth"),
    gpt_api_key: $("sGptKey").value, gpt_base_url: $("sGptUrl").value, gpt_model: $("sGptModel").value,
    gemini_api_key: $("sGeminiKey").value, gemini_base_url: $("sGeminiUrl").value, gemini_model: $("sGeminiModel").value,
    claude_path: $("sClaudePath").value,
    reply_words: +$("sWords").value || S.config.reply_words,   // 清空 = 不改
    review_rounds: +$("sReview").value || S.config.review_rounds,
    claude_tools_first_turn: $("sTools").checked, final_synthesis: $("sSynth").checked,
  })) };
  $("sGptKey").value = $("sGeminiKey").value = "";
  renderAiCards(); authStatus(); if (!silent) toast("已儲存");
}
const setRadio = (n, v) => { const r = document.querySelector(`input[name=${n}][value=${v}]`); if (r) r.checked = true; };
const getRadio = (n) => (document.querySelector(`input[name=${n}]:checked`) || {}).value;
function authStatus() {
  const c = S.config, m = getRadio("gptAuth"), g = getRadio("gemAuth");
  if (!$("st_claude")) return;
  $("gptCli").classList.toggle("hidden", m !== "cli"); $("gptKey").classList.toggle("hidden", m !== "key");
  $("gemCli").classList.toggle("hidden", g !== "cli"); $("gemKey").classList.toggle("hidden", g !== "key");
  for (const id of Object.keys(AIS)) {
    if (!$("st_" + id)) continue;
    const st = c.cli?.[id] || {};
    $("st_" + id).innerHTML = st.logged ? `<span class="ok">已用 ${st.account}登入</span>`
      : st.logged === null ? `<span class="dim">登入狀態檢查中…</span>`
      : st.found ? `<span class="bad">已安裝，尚未登入</span><small class="dim">${REMOTE() ? "要在電腦上登入" : `按下方按鈕登入 ${st.account}`}</small>`
      : `<span class="bad">尚未安裝</span><small class="dim">${REMOTE() ? "要在電腦上安裝" : "按下方按鈕，會開一個視窗自動安裝並帶你登入"}</small>`;
    const btn = document.querySelector(`[data-login=${id}]`);
    btn.textContent = loginLabel(id); btn.className = `btn ${st.logged ? "ghost" : "primary"} tiny`;
  }
}
document.querySelectorAll("input[name=gptAuth],input[name=gemAuth]").forEach((r) => (r.onchange = authStatus));
document.querySelectorAll("[data-login]").forEach((b) => (b.onclick = () => linkAI(b.dataset.login)));
document.querySelectorAll("[data-test]").forEach((b) => (b.onclick = async () => {
  const ai = b.dataset.test, out = $("t_" + ai); out.className = "test-msg"; out.textContent = "測試中…";
  try { await saveSettings(true); const r = await api("/api/test-ai", { ai }); out.textContent = plain(r.msg).replace(/^✓ /, ""); out.className = "test-msg " + (r.msg.startsWith("✓") ? "ok" : "bad"); }
  catch (e) { out.textContent = plain(e.message); out.className = "test-msg bad"; }
}));
$("closeSettings").onclick = () => $("settingsModal").classList.add("hidden");
$("saveSettings").onclick = async () => { try { await saveSettings(); $("settingsModal").classList.add("hidden"); } catch (e) { toast(e.message, true); } };

setInterval(() => { if (!REMOTE()) api("/api/beat", {}).catch(() => { }); }, 4000);
boot();
