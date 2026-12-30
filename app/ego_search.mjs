// 由 App 透過 ego-browser 執行：用 Bing 搜尋關鍵字，過濾掉不相干的，讀前幾個網頁的文字，印出 JSON。
// App 會在這個檔案最前面加上一行 `const job = {...};`（用 json.dumps 產生的 ASCII JSON，
// 關鍵字只是字串資料，不會變成程式碼），再從標準輸入交給 `ego-browser nodejs`。
/* global job, profiles, createTaskSpace */
const MARK = "@@EGO_RESULT@@";

// 只開公開網頁：擋本機 / 內網 / 非 http(s) / 信箱、登入、帳號這類可能看到你個人資料的頁面
const BLOCK_HOST = /(^localhost$|^127\.|^10\.|^192\.168\.|^172\.(1[6-9]|2\d|3[01])\.|^169\.254\.|^0\.|^\[|\.local$|\.internal$|\.lan$)/i;
const BLOCK_SITE = /(^|\.)(mail\.google\.com|accounts\.google\.com|myaccount\.google\.com|drive\.google\.com|docs\.google\.com|outlook\.(live|office)\.com|login\.|signin\.|auth\.|account\.|accounts\.|bank|paypal\.com|facebook\.com|instagram\.com|messenger\.com|line\.me|web\.whatsapp\.com|discord\.com|chatgpt\.com|claude\.ai|github\.com\/settings)/i;
// 成人網站：Bing 嚴格安全搜尋之外的第二道
const BLOCK_ADULT = /(porn|hentai|xvideos|xnxx|xhamster|redtube|spankbang|jable|missav|avgle|javdb|javbus|\.xxx$|\.sex$|\.adult$)/i;
function safeUrl(u) {
  try {
    const x = new URL(u);
    if (!/^https?:$/.test(x.protocol) || x.username || x.password) return false;
    if (BLOCK_ADULT.test(x.hostname) || BLOCK_HOST.test(x.hostname) || BLOCK_SITE.test(x.hostname + x.pathname)) return false;
    return true;
  } catch { return false; }
}

// ---- 過濾不相干的網站 ----
// 關鍵字照空白分成幾個詞，四成以上（至少兩個）對得到才算相關；中文詞太長時，三分之一的兩字組對到就算。
// 年份不算：「2026 台灣旅遊」不是在講「台灣 2026 基本工資」。site: 這類搜尋指令也不算
const RUN = /[a-z0-9][a-z0-9.+#]*|[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]+/g;
function terms(q) {
  const all = [...new Set(q.normalize("NFKC").toLowerCase().replace(/(^|\s)-?[a-z]+:\S+/g, " ").match(RUN) || [])]
    .filter((w) => w.length > 1 && !/^(the|and|for|of|in|to|is|on|vs|how|what|official|官方|官網|說明)$/.test(w));
  const main = all.filter((w) => !/^((19|20)\d\d|年)$/.test(w));
  return main.length ? main : all;
}
function relevant(q, text) {
  const want = terms(q), t = text.normalize("NFKC").toLowerCase();
  const hit = want.filter((w) => {
    if (/^[a-z0-9]/.test(w)) return t.split(w).slice(0, -1).some((before) => !/[a-z0-9]$/.test(before));   // go 不能對到 mango
    const two = [...w].slice(1).map((ch, i) => [...w][i] + ch);
    return two.filter((x) => t.includes(x)).length >= Math.ceil(two.length / 3);
  });
  return hit.length >= Math.min(want.length, Math.max(2, Math.ceil(want.length * 0.4)));
}

const out = { ok: true, results: [], profile: "" };
let task;
try {
  const profs = await profiles();
  const ai = profs.find((p) => /ai|競技場/i.test(p.name || ""));
  out.profile = ai ? "ai" : "default";
  task = await createTaskSpace(job.space, ai ? { profileId: ai.id } : undefined);
  // 最多同時開 4 個分頁（ego 建議不超過 5 個），做完一個接下一個
  const pages = [task.page("p1")];
  const each = async (list, fn) => {
    while (pages.length < Math.min(4, list.length)) pages.push(await task.newPage());
    let i = 0;
    await Promise.all(pages.map(async (p) => { while (i < list.length) await fn(p, list[i++]); }));
  };
  const n = job.per_query || 2;
  out.results = job.queries.map((q) => ({ q, hits: [] }));
  await each(out.results, async (page, item) => {
    try {
      // Bing（DuckDuckGo 會對自動化跳出人機驗證，不繞過它）；adlt=strict：嚴格安全搜尋
      await page.goto("https://www.bing.com/search?setlang=zh-Hant&adlt=strict&q=" + encodeURIComponent(item.q), { timeout: 20000 });
      const found = await page.evaluate(() => [...document.querySelectorAll("li.b_algo")].map((r) => {
        const a = r.querySelector("h2 a"); let href = a?.href || "";
        // 結果連結是 bing.com/ck/a?...&u=a1<base64url 網址> 的轉址：先解出真正的網址，解不出來就跳過
        try {
          const u = new URL(href);
          if (/(^|\.)bing\.com$/.test(u.hostname) && u.pathname.startsWith("/ck/")) {
            const enc = (u.searchParams.get("u") || "").replace(/^a1/, "").replace(/-/g, "+").replace(/_/g, "/");
            href = enc ? decodeURIComponent(escape(atob(enc + "===".slice((enc.length + 3) % 4)))) : "";
          }
        } catch { href = ""; }
        const snip = r.querySelector(".b_caption p, .b_lineclamp2, .b_lineclamp3, .b_paractl");
        return { title: a?.textContent?.trim() || "", url: href, snippet: snip?.textContent?.trim() || "" };
      }).filter((h) => h.url && !/(^https?:\/\/)?([^/]*\.)?bing\.com\//.test(h.url)));
      const seen = new Set();
      item.hits = found.filter((h) => safeUrl(h.url) && relevant(item.q, `${h.title} ${h.snippet} ${h.url}`) && !seen.has(h.url) && seen.add(h.url)).slice(0, n * 2)   // 多的是候補
        .map((h) => ({ title: h.title.slice(0, 200), url: h.url, snippet: h.snippet.slice(0, 300), text: "" }));
      if (!found.length) item.error = "搜尋沒有結果（可能需要人工驗證）";
      else if (!item.hits.length) item.error = "沒有找到相關的網頁";
    } catch (e) { item.error = String(e && e.message || e).slice(0, 200); }
  });
  const read = async (page, { q, hit }) => {
    try {   // 先拒絕通知和定位：網站跳出權限視窗時 ego 會把控制權交給使用者，整次查資料就失敗
      const { targetInfo } = await page.cdp("Target.getTargetInfo");
      for (const name of ["notifications", "geolocation"]) {
        await page.cdp("Browser.setPermission", { permission: { name }, setting: "denied", origin: new URL(hit.url).origin, browserContextId: targetInfo.browserContextId });
      }
    } catch {}
    let old = "";
    try {
      old = await page.url();
      await page.goto(hit.url, { timeout: 15000 });
    } catch {}   // 載入太久：已經出來的文字還是可以讀
    try {
      const at = await page.url();
      if (at === old) return;   // 根本沒打開：不要把上一頁的內容當成這一頁
      if (!safeUrl(at)) { hit.off = true; return; }   // 轉到這台電腦、家裡的網路或個人頁面：不能讀
      const text = await page.evaluate(() => {
        for (const e of document.querySelectorAll("nav, footer, [role=navigation]")) e.remove();   // 選單和頁尾不是內容
        const root = document.querySelector("article, main, [role=main]") || document.body;
        const see = root?.innerText || "", more = [];
        // 收在分頁或「看更多」裡的（例如詳細規格）：看不到，但寫在網頁裡。太短的多半是沒用到的提示（例如「已售完」），不算
        for (const e of root?.querySelectorAll("*") || []) {
          if (more.some((x) => x.contains(e)) || /^(script|style|noscript|template|svg|select|option|dialog)$/i.test(e.tagName) || (e.textContent || "").trim().length < 150 || getComputedStyle(e).display !== "none") continue;
          e.style.setProperty("display", "block", "important"); more.push(e);
        }
        return [see, ...more.map((e) => e.innerText)].join("\n").replace(/\n{3,}/g, "\n\n").trim().slice(0, 30000);
      });
      // 打開後內容不相干（轉到首頁、要登入、人機驗證、標題騙人）：不給 AI 看
      if (text && !relevant(q, text)) hit.off = true;
      else hit.text = text.slice(0, job.chars || 30000);
    } catch {}
  };
  // 先讀前面幾個；不相干或讀不到的，用候補補一次
  const good = (r) => r.hits.filter((h) => h.text);
  await each(out.results.flatMap((r) => r.hits.slice(0, n).map((hit) => ({ q: r.q, hit }))), read);
  await each(out.results.flatMap((r) => r.hits.slice(n, n + n - good(r).length).map((hit) => ({ q: r.q, hit }))), read);
  for (const r of out.results) {
    const any = r.hits.length;
    r.hits = [...good(r), ...r.hits.slice(0, n).filter((h) => !h.text && !h.off)].slice(0, n);   // 都讀不到時，至少留搜尋結果的摘要
    if (any && !r.hits.length) r.error = "找到的網頁內容都跟問題無關，已略過";
  }
} catch (e) {
  out.ok = false; out.error = String(e && e.message || e).slice(0, 300);
} finally {
  try { if (task) await task.finish({ keep: [] }); } catch {}
}
console.log(MARK + JSON.stringify(out) + MARK);
