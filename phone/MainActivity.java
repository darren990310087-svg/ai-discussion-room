package tw.local.aidiscuss;

import android.Manifest;
import android.app.Activity;
import android.app.KeyguardManager;
import android.app.PendingIntent;
import android.content.ActivityNotFoundException;
import android.content.BroadcastReceiver;
import android.content.ClipData;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ActivityInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.hardware.biometrics.BiometricManager.Authenticators;
import android.hardware.biometrics.BiometricPrompt;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.Uri;
import android.net.http.SslError;
import android.os.Build;
import android.os.Bundle;
import android.os.CancellationSignal;
import android.os.SystemClock;
import android.provider.Settings;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.security.keystore.UserNotAuthenticatedException;
import android.text.InputType;
import android.util.Base64;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.SslErrorHandler;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.util.concurrent.FutureTask;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;
import org.json.JSONException;
import org.json.JSONObject;

/** 手機 App：先用指紋、臉部或手機密碼解鎖，才拿得到連電腦的鑰匙；畫面就是電腦上的那一套，透過 Tailscale 連過去。 */
public class MainActivity extends Activity {
    static final String KEY = "token";
    static final int BG = 0xFF1C1834, INK = 0xFFFFF8EA, SOFT = 0xFFCFC5EA, MARK = 0xFFFFC93C, CARD = 0xFF2C2650;
    static final int ASK = Authenticators.BIOMETRIC_STRONG | Authenticators.DEVICE_CREDENTIAL;
    static final long STAY = 60_000;   // 離開 App 超過這麼久，回來要重新解鎖
    static final Pattern HOST = Pattern.compile("[a-z0-9-]+(\\.[a-z0-9-]+)+\\.ts\\.net");

    static final String TAILSCALE = "com.tailscale.ipn";

    SharedPreferences saved;
    FrameLayout root;
    WebView web;
    View panel;                        // 蓋在網頁上面的畫面：配對、解鎖、連不上
    ValueCallback<Uri[]> picking;
    boolean asking, open, failed;      // 正在解鎖、已經解鎖、這次網頁沒載入成功
    long left;
    String linkHost = "", linkCode = "";   // 從 QR 碼的頁面帶過來的
    Scan scan;                         // 正在掃 QR 碼
    int newest;                        // 電腦上附的手機版是第幾版
    static Runnable updateFailed;      // 更新沒裝成功時要做的事
    static final int HOLD = 5000;   // 更新畫面是自己跳出來的，一跳出來就開始裝：「取消安裝」先鎖 5 秒，免得手指剛好按到
    static MainActivity current;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        current = this;
        saved = getSharedPreferences("app", MODE_PRIVATE);
        if (Build.VERSION.SDK_INT >= 33) setRecentsScreenshotEnabled(false);   // 最近使用的 App 清單不要露出內容
        else getWindow().setFlags(WindowManager.LayoutParams.FLAG_SECURE, WindowManager.LayoutParams.FLAG_SECURE);
        getWindow().setStatusBarColor(BG);
        getWindow().setNavigationBarColor(BG);
        root = new FrameLayout(this);
        root.setBackgroundColor(BG);
        root.setFitsSystemWindows(true);
        setContentView(root);
        takeLink(getIntent());
        if (saved.contains(KEY)) lock(); else pairPage("");
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        if (takeLink(i) && !saved.contains(KEY) && !asking) pairPage("");
    }

    /** 別的網頁也能叫出這個連結，所以只幫忙填好，一定要使用者看過、按下配對才會連。 */
    boolean takeLink(Intent i) {
        Uri u = i == null ? null : i.getData();
        if (u == null || !"aidiscuss".equals(u.getScheme()) || u.isOpaque()) return false;
        String h = u.getQueryParameter("h"), c = u.getQueryParameter("c");
        if (h == null || c == null || !HOST.matcher(h).matches() || !c.matches("\\d{8}")) return false;
        linkHost = h;
        linkCode = c;
        return true;
    }

    @Override
    protected void onStart() {
        super.onStart();
        if (open && ask() && SystemClock.elapsedRealtime() - left > STAY) lock();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (!open && !asking && saved.contains(KEY) && panel != null && "lock".equals(panel.getTag())) unlock();
        if (panel != null && "join".equals(panel.getTag())) joinPage("");   // 從 Play 商店回來：可能裝好了
    }

    @Override
    protected void onPause() {
        if (scan != null) pairPage("");   // 離開畫面就關掉相機
        super.onPause();
    }

    @Override
    protected void onStop() {
        left = SystemClock.elapsedRealtime();
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        if (current == this) { current = null; updateFailed = null; }
        if (web != null) web.destroy();
        super.onDestroy();
    }

    // ---------- 解鎖 ----------
    void lock() {
        open = false;
        LinearLayout p = page("已鎖定", "用指紋、臉部或手機的螢幕鎖解開。", "lock");
        button(p, "解鎖", true, v -> unlock());
    }

    void unlock() {
        owner("解鎖 AI協作討論室", () -> {
            open = true;
            if (web != null && !failed) { if (!offer()) show(null); return; }   // 畫面還在，不用重新載入
            String token;
            try {
                token = read();
            } catch (UserNotAuthenticatedException e) {   // 解鎖後隔太久才輪到這裡
                broken("解鎖已經過期，請再試一次。");
                return;
            } catch (Exception e) {   // 換過螢幕鎖或金鑰壞掉：舊的鑰匙解不開了
                forget("手機的螢幕鎖改過，舊的鑰匙已經不能用。請重新配對。");
                return;
            }
            connect(token);
        });
    }

    /** 打開 App 要不要驗證本人：使用者可以關掉，預設要。 */
    boolean ask() { return saved.getBoolean("ask", true); }

    void owner(String title, Runnable then) {
        if (ask()) verify(title, then); else then.run();
    }

    void options() {
        LinearLayout p = page("手機版設定", "關掉後，打開 App 不用再驗證。拿到你的手機、而且手機沒有鎖住的人，就能直接叫 AI 改你電腦上的專案。", "options");
        Switch s = new Switch(this);
        s.setText("打開時驗證本人");
        s.setTextSize(18);
        s.setTextColor(INK);
        s.setMinHeight(dp(52));
        s.setChecked(ask());
        p.addView(s, row());
        s.setOnClickListener(v -> {
            boolean want = s.isChecked();
            s.setChecked(!want);   // 驗證過才算數；取消就維持原樣
            verify(want ? "打開驗證" : "關閉驗證", () -> {
                try {
                    String token = read();
                    keep(saved.getString("host", ""), token, want);
                    options();
                } catch (Exception e) {
                    forget("設定沒有改成，鑰匙已經不能用。請重新配對。");
                }
            });
        });
        button(p, "解除綁定，換一台電腦", false, v -> unpairPage());
        button(p, "返回", true, v -> show(null));
    }

    void unpairPage() {
        LinearLayout p = page("解除綁定這台電腦？", saved.getString("host", "") + "\n\n解除後，這支手機就不能再連這台電腦，可以改連別台。電腦上的討論紀錄不會刪除，以後也能再配對回來。", "unpair");
        button(p, "解除綁定", true, v -> owner("解除綁定", this::unpair));
        button(p, "返回", false, v -> { if (web != null && !failed) show(null); else unlock(); });
    }

    /** 先請電腦移除這支手機，再刪掉手機上的鑰匙。舊電腦連不到也要能換新電腦。 */
    void unpair() {
        String host = saved.getString("host", "");
        page("解除綁定中…", host, "busy");
        work(() -> { call(host, "/api/unpair", read(), new JSONObject()); return ""; }, x -> unpaired("已經解除綁定。"),
                e -> unpaired(e instanceof Refused && ((Refused) e).code == 403 ? "已經解除綁定。" : "手機已經解除綁定，但連不到舊電腦。之後請在那台電腦的「設定 → 手機連線」把這支手機移除。"));
    }

    void unpaired(String note) {
        saved.edit().remove("host").commit();
        linkHost = linkCode = "";
        forget(note);
    }

    /** 重新讀取：有新版就更新，沒有就重新載入畫面；畫面壞了或連不上才從頭連一次。 */
    void reconnect() {
        saved.edit().remove("tried").commit();   // 更新時誤按取消的，這裡可以再更新一次
        if (web == null || failed) { failed = true; unlock(); }
        else if (!offer()) web.reload();
    }

    /** 一定要通過手機本身的驗證。沒有設定螢幕鎖的手機不能用。 */
    void verify(String title, Runnable then) {
        if (asking) return;
        if (!getSystemService(KeyguardManager.class).isDeviceSecure()) {
            LinearLayout p = page("請先設定螢幕鎖", "這個 App 會連到你的電腦，所以手機一定要有密碼、圖形、指紋或臉部辨識。設定好再回來。", "lock");
            button(p, "打開手機設定", true, v -> go(new Intent(Settings.ACTION_SECURITY_SETTINGS)));
            button(p, "設定好了", false, v -> { if (saved.contains(KEY)) lock(); else pairPage(""); });
            return;
        }
        asking = true;
        new BiometricPrompt.Builder(this).setTitle(title).setAllowedAuthenticators(ASK).build().authenticate(new CancellationSignal(), getMainExecutor(), new BiometricPrompt.AuthenticationCallback() {
            @Override
            public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult r) {
                asking = false;
                then.run();
            }

            @Override
            public void onAuthenticationError(int code, CharSequence why) {   // 取消或失敗：留在原本的畫面，按鈕可以再試
                asking = false;
                if (panel != null && "lock".equals(panel.getTag())) panel.setTag("wait");   // 不要一直自己跳出來
            }
        });
    }

    // ---------- 鑰匙：用手機硬體保管的金鑰加密。要驗證本人時，解鎖後 2 分鐘內才能用 ----------
    SecretKey key(boolean make, boolean ask) throws Exception {
        KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        if (!make) return (SecretKey) ks.getKey(KEY, null);
        KeyGenerator g = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        g.init(new KeyGenParameterSpec.Builder(KEY, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).setKeySize(256)
                .setUserAuthenticationRequired(ask)
                .setUserAuthenticationParameters(120, KeyProperties.AUTH_BIOMETRIC_STRONG | KeyProperties.AUTH_DEVICE_CREDENTIAL).build());
        return g.generateKey();
    }

    void keep(String host, String token, boolean ask) throws Exception {
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.ENCRYPT_MODE, key(true, ask));
        byte[] data = c.doFinal(token.getBytes(StandardCharsets.UTF_8));
        if (!saved.edit().putBoolean("ask", ask).putString("host", host).putString("iv", Base64.encodeToString(c.getIV(), Base64.NO_WRAP)).putString(KEY, Base64.encodeToString(data, Base64.NO_WRAP)).commit())
            throw new IOException("手機空間不足，存不了配對資料");
    }

    String read() throws Exception {
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.DECRYPT_MODE, key(false, true), new GCMParameterSpec(128, Base64.decode(saved.getString("iv", ""), Base64.NO_WRAP)));
        return new String(c.doFinal(Base64.decode(saved.getString(KEY, ""), Base64.NO_WRAP)), StandardCharsets.UTF_8);
    }

    void forget(String why) {
        saved.edit().remove(KEY).remove("iv").commit();   // 網址留著，重新配對不用再打一次
        open = false;
        dropWeb();
        pairPage(why);
    }

    // ---------- 配對 ----------
    /** Tailscale 連上時，手機會有一個 100.64.0.0/10 的位址，而且網路介面是 tun。別家的 VPN、電信業者的網路都不算。 */
    static boolean tailscale(String dev, byte[] ip) {
        return dev != null && dev.startsWith("tun") && ip.length == 4 && ip[0] == 100 && (ip[1] & 0xC0) == 64;
    }

    boolean joined() {
        ConnectivityManager c = getSystemService(ConnectivityManager.class);
        for (Network n : c.getAllNetworks()) {
            LinkProperties x = c.getLinkProperties(n);
            if (x != null) for (LinkAddress a : x.getLinkAddresses()) if (tailscale(x.getInterfaceName(), a.getAddress().getAddress())) return true;
        }
        return false;
    }

    /** 沒裝 Tailscale 就給下載連結，裝了沒連線就幫忙打開它。 */
    void joinPage(String why) {
        Intent app = getPackageManager().getLaunchIntentForPackage(TAILSCALE);
        LinearLayout p = page(app == null ? "先安裝 Tailscale" : "打開 Tailscale", (app == null ? "手機要靠 Tailscale 才連得到你的電腦，這支手機還沒有安裝。\n\n安裝好之後，" : "這支手機已經有 Tailscale，但還沒連線。\n\n打開後，")
                + "登入跟電腦一樣的帳號，再打開連線開關，然後回到這裡。偵測到連線後才能按「繼續」。", "join");
        if (!why.isEmpty()) text(p, why, 15, MARK);
        button(p, app == null ? "下載 Tailscale" : "打開 Tailscale", true, v -> go(app == null ? new Intent(Intent.ACTION_VIEW, Uri.parse("https://play.google.com/store/apps/details?id=" + TAILSCALE)) : app));
        Button next = button(p, "", false, v -> pairPage(why));
        watch(panel, next);
    }

    /** 每秒看一次 Tailscale 連上了沒；離開這一頁就停。 */
    void watch(View mine, Button next) {
        if (panel != mine || isDestroyed()) return;
        boolean ok = joined();
        next.setEnabled(ok);
        next.setAlpha(ok ? 1 : .5f);
        next.setText(ok ? "已經連上，繼續" : "還沒偵測到連線…");
        next.setTextColor(ok ? BG : INK);
        next.setBackground(box(ok ? MARK : CARD));
        root.postDelayed(() -> watch(mine, next), 1000);
    }

    void scanPage() {
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.CAMERA}, 2);
            return;
        }
        LinearLayout p = page("掃描 QR 碼", "對準電腦上「設定 → 手機連線」裡的 QR 碼。", "scan");
        LinearLayout.LayoutParams at = row();
        at.height = dp(340);
        TextView note = new TextView(this);
        scan = new Scan(this, getDisplay().getRotation() * 90, t -> {   // Surface.ROTATION_90 是 1，依此類推
            if (t == null) { pairPage("相機打不開，可能有別的 App 正在用。可以再試一次，或自己填下面兩格。"); return; }
            Matcher m = Scan.LINK.matcher(t);
            if (m.matches()) {
                linkHost = m.group(1);
                linkCode = m.group(3);
                Button go = pairPage("");
                if (go != null) go.performClick();   // 使用者自己拿著手機掃的，不用再按一次
            } else note.setText(t.contains(TAILSCALE) ? "這是安裝 Tailscale 用的 QR 碼。手機連上 Tailscale 後，電腦過幾秒會換成配對用的。" : "這不是電腦上配對用的 QR 碼。");
        });
        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_LOCKED);
        p.addView(scan, at);
        note.setTextSize(15);
        note.setTextColor(MARK);
        note.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        p.addView(note, row());
        button(p, "返回", false, v -> pairPage(""));
    }

    @Override
    public void onRequestPermissionsResult(int req, String[] what, int[] ok) {
        if (req != 2 || ok.length == 0) return;
        if (ok[0] == PackageManager.PERMISSION_GRANTED) scanPage();
        else pairPage("沒有允許使用相機，所以不能掃描。可以到手機設定允許，或自己填下面兩格。");
    }

    /** 回傳「配對」按鈕；Tailscale 沒連上就先去連，回傳 null。 */
    Button pairPage(String why) {
        if (!joined()) { joinPage(why); return null; }
        LinearLayout p = page("連到你的電腦", linkCode.isEmpty() ? "電腦打開 AI協作討論室的「設定 → 手機連線」，再按下面的按鈕掃 QR 碼。\n\n不能掃的話，把電腦上顯示的位置和 8 位數字填在下面。" : "已經幫你填好了。確認下面的位置跟電腦上顯示的一樣，再按「配對」。", "pair");
        if (linkCode.isEmpty()) button(p, "掃描 QR 碼", true, v -> scanPage());
        EditText host = field(p, "這台電腦的位置，例如 my-pc.tail1234.ts.net", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        host.setText(linkHost.isEmpty() ? saved.getString("host", "") : linkHost);
        EditText code = field(p, "8 位數配對碼", InputType.TYPE_CLASS_NUMBER);
        code.setText(linkCode);
        TextView note = text(p, why, 15, MARK);
        note.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        Button b = button(p, "配對", !linkCode.isEmpty(), null);
        b.setOnClickListener(v -> {
            Matcher m = HOST.matcher(host.getText().toString().trim().toLowerCase(Locale.ROOT).replaceFirst("^https://", "").replaceFirst("(:\\d+)?/?$", ""));
            String c = code.getText().toString().replaceAll("\\D", "");
            if (!m.matches()) { note.setText("電腦的位置不對：最後要是 .ts.net，請照電腦上顯示的填。"); return; }
            if (c.length() != 8) { note.setText("配對碼是 8 位數字。"); return; }
            owner("確認是你本人", () -> {
                b.setEnabled(false);
                linkCode = "";   // 只能用一次
                note.setText("正在配對…第一次可能要等半分鐘");
                work(() -> {
                    JSONObject r = call(m.group(), "/api/pair", null, new JSONObject().put("code", c).put("name", Build.MANUFACTURER + " " + Build.MODEL));
                    keep(m.group(), r.getString("token"), ask());
                    return r.getString("token");
                }, token -> { open = true; connect(token); }, e -> { b.setEnabled(true); note.setText(why(e)); });
            });
        });
        return b;
    }

    // ---------- 連線 ----------
    interface Job { String run() throws Exception; }
    interface Got<T> { void run(T x); }

    void work(Job job, Got<String> ok, Got<Exception> bad) {
        new Thread(() -> {
            try {
                String x = job.run();
                runOnUiThread(() -> { if (!isDestroyed()) ok.run(x); });
            } catch (Exception e) {
                runOnUiThread(() -> { if (!isDestroyed()) bad.run(e); });
            }
        }).start();
    }

    static class Refused extends IOException {
        final int code;
        Refused(int code, String why) { super(why); this.code = code; }
    }

    static JSONObject call(String host, String path, String token, JSONObject body) throws IOException, JSONException {
        HttpURLConnection c = (HttpURLConnection) new URL("https://" + host + ":8443" + path).openConnection();
        try {
            c.setConnectTimeout(20_000);
            c.setReadTimeout(40_000);   // 第一次連線時，Tailscale 要先申請憑證
            c.setInstanceFollowRedirects(false);
            if (token != null) c.setRequestProperty("X-Token", token);
            if (body != null) {
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "application/json");
                c.getOutputStream().write(body.toString().getBytes(StandardCharsets.UTF_8));
            }
            int code = c.getResponseCode();
            String text;
            try (InputStream in = code < 400 ? c.getInputStream() : c.getErrorStream()) {
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                byte[] buf = new byte[8192];
                for (int n; in != null && (n = in.read(buf)) > 0 && out.size() < 4_000_000; ) out.write(buf, 0, n);
                text = out.toString("UTF-8");
            }
            if (code == 200) return new JSONObject(text);
            String why = "";
            try { why = new JSONObject(text).optString("error"); } catch (JSONException e) { /* 不是 App 回的 */ }
            throw new Refused(code, why);
        } finally {
            c.disconnect();
        }
    }

    static String why(Exception e) {
        if (e instanceof Refused && !e.getMessage().isEmpty()) return e.getMessage();
        if (e instanceof Refused) return "連到電腦了，但 AI協作討論室沒有開，或手機連線沒有打開。";
        if (e instanceof java.net.UnknownHostException) return "找不到電腦。請確認手機的 Tailscale 已經連線、電腦的位置沒有打錯。";
        if (e instanceof IOException) return "連不到電腦。請確認電腦開著、沒有睡眠，兩邊的 Tailscale 都有連線，AI協作討論室也開著。";
        return "出錯了：" + e.getClass().getSimpleName() + "。請再試一次。";
    }

    /** 先問電腦這把鑰匙還能不能用，再打開畫面：這樣才說得出是哪裡有問題。 */
    void connect(String token) {
        String host = saved.getString("host", "");
        page("連線中…", host, "busy");
        work(() -> { newest = call(host, "/api/state?fast=1", token, null).getJSONObject("config").optInt("apk"); return token; }, t -> {
            if (newer()) update(host, () -> { if (open) openWeb(host, t); else failed = true; }); else openWeb(host, t);
        }, e -> {
            if (e instanceof Refused && ((Refused) e).code == 403) forget("這支手機已經沒有權限，請重新配對。");
            else broken(why(e));
        });
    }

    void openWeb(String host, String token) {
        updateFailed = null;   // 已經在用了：更新之後才失敗也不要重新載入
        dropWeb();
        failed = false;
        web = makeWeb(host);
        root.addView(web, 0, fill());
        web.loadUrl("https://" + host + ":8443/#t=" + token);   // # 後面的不會送到網路上，也不會留在紀錄裡
    }

    // ---------- 自動更新：電腦上附的手機版比較新，就從電腦下載來裝。Android 只接受同一把簽章的更新 ----------
    int mine() {
        try {
            return (int) getPackageManager().getPackageInfo(getPackageName(), 0).getLongVersionCode();
        } catch (PackageManager.NameNotFoundException e) {
            return Integer.MAX_VALUE;
        }
    }

    boolean newer() { return newest > mine() && saved.getInt("tried", 0) < newest; }

    /** 用到一半時電腦換了新版。沒更新成功就重新載入畫面。 */
    boolean offer() {
        if (web == null || !newer()) return false;
        update(saved.getString("host", ""), () -> { if (open && web != null) web.reload(); else failed = true; });
        return true;
    }

    void update(String host, Runnable otherwise) {
        updateFailed = otherwise;
        LinearLayout p = page("正在更新手機 App", "電腦上有新版。裝好之後 App 會自動關閉，再打開一次就可以用。\n\n第一次更新時，手機可能會問要不要允許，請選允許。", "busy");
        Button skip = button(p, "取消安裝（5 秒後才能按）", false, v -> cancelUpdate());
        skip.setEnabled(false);
        skip.setAlpha(.5f);
        skip.postDelayed(() -> { skip.setEnabled(true); skip.setAlpha(1); skip.setText("取消安裝"); }, HOLD);
        // 最後要不要裝，在畫面的執行緒上決定，跟按按鈕排同一個隊：下載完之前就按了，就不會再裝
        FutureTask<Boolean> go = new FutureTask<>(() -> updateFailed == otherwise);
        work(() -> { install(host, go); return ""; }, x -> { }, e -> { if (updateFailed == otherwise) skipUpdate(); });
    }

    /** 使用者取消：正在下載或等同意的都丟掉，這一版不再自動跳出來，要裝就按設定裡的「更新手機版」。 */
    void cancelUpdate() {
        saved.edit().putInt("tried", newest).commit();
        PackageInstaller all = getPackageManager().getPackageInstaller();
        try {
            for (PackageInstaller.SessionInfo s : all.getMySessions()) all.abandonSession(s.getSessionId());
        } catch (RuntimeException e) { /* 剛好已經裝完或自己收掉了 */ }
        skipUpdate();
    }

    static void skipUpdate() {
        Runnable r = updateFailed;
        updateFailed = null;
        if (r != null) r.run();
    }

    void install(String host, FutureTask<Boolean> go) throws Exception {
        PackageInstaller all = getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams p = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        p.setAppPackageName(getPackageName());
        if (Build.VERSION.SDK_INT >= 31) p.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
        int id = all.createSession(p);
        boolean sent = false;
        HttpURLConnection c = (HttpURLConnection) new URL("https://" + host + ":8443/" + Uri.encode("AI協作討論室-手機版.apk")).openConnection();
        try (PackageInstaller.Session s = all.openSession(id)) {
            c.setConnectTimeout(20_000);
            c.setReadTimeout(40_000);
            c.setInstanceFollowRedirects(false);
            if (c.getResponseCode() != 200) throw new IOException("下載不到");
            try (InputStream in = c.getInputStream(); OutputStream out = s.openWrite("app", 0, -1)) {
                byte[] buf = new byte[65536];
                long all0 = 0;
                for (int n; (n = in.read(buf)) > 0; ) {
                    if ((all0 += n) > 50_000_000) throw new IOException("檔案太大");
                    out.write(buf, 0, n);
                }
                s.fsync(out);
            }
            runOnUiThread(go);
            if (!go.get()) return;
            saved.edit().putInt("tried", newest).commit();   // 每一版只自動裝一次：取消或裝不起來就照常使用，不會每次都卡在這裡。下載失敗不算，下次再試
            s.commit(PendingIntent.getBroadcast(this, 0, new Intent(this, Updated.class), PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_MUTABLE).getIntentSender());
            sent = true;
        } finally {
            c.disconnect();
            if (!sent) all.abandonSession(id);
        }
    }

    /** 系統回報安裝結果。裝成功的話 App 已經被關掉，不會走到這裡。 */
    public static class Updated extends BroadcastReceiver {
        @Override
        public void onReceive(Context x, Intent i) {
            int st = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
            Intent ask = st == PackageInstaller.STATUS_PENDING_USER_ACTION ? (Intent) i.getParcelableExtra(Intent.EXTRA_INTENT) : null;
            if (ask != null && current != null && updateFailed != null) current.go(ask);   // 手機要使用者自己按一次同意
            else if (st != PackageInstaller.STATUS_SUCCESS) skipUpdate();
        }
    }

    void broken(String why) {
        failed = true;
        LinearLayout p = page("連不上電腦", why, "error");
        button(p, "再試一次", true, v -> unlock());
        Intent app = joined() ? null : getPackageManager().getLaunchIntentForPackage(TAILSCALE);
        if (app != null) button(p, "Tailscale 沒有連線，打開它", false, v -> go(app));
        button(p, "解除綁定，換一台電腦", false, v -> unpairPage());
    }

    // ---------- 網頁 ----------
    void dropWeb() {
        if (web == null) return;
        root.removeView(web);
        web.destroy();
        web = null;
    }

    WebView makeWeb(String host) {
        WebView w = new WebView(this);
        w.setBackgroundColor(BG);
        WebSettings s = w.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setGeolocationEnabled(false);
        try {   // 讓設定頁知道這支手機裝的是哪一版
            s.setUserAgentString(s.getUserAgentString() + " AIDiscuss/" + getPackageManager().getPackageInfo(getPackageName(), 0).versionName + " (" + mine() + ")");
        } catch (PackageManager.NameNotFoundException e) { /* 自己一定找得到 */ }
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        w.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if ("aidiscuss".equals(u.getScheme())) {
                    if (String.valueOf(u.getQueryParameter("v")).matches("\\d{1,6}")) newest = Integer.parseInt(u.getQueryParameter("v"));
                    if (!open) return true;
                    switch (String.valueOf(u.getHost())) {
                        case "options": options(); break;
                        case "unpair": unpairPage(); break;
                        case "reconnect": reconnect(); break;
                        case "update": offer(); break;
                    }
                    return true;
                }   // 網頁上的按鈕
                if ("https".equals(u.getScheme()) && (host + ":8443").equalsIgnoreCase(u.getAuthority())) return false;
                if ("https".equals(u.getScheme()) || "http".equals(u.getScheme())) go(new Intent(Intent.ACTION_VIEW, u).addCategory(Intent.CATEGORY_BROWSABLE));   // 別的網站用手機的瀏覽器開，拿不到這裡的鑰匙
                return true;
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                if (v == web && !failed && open) show(null);
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (v == web && r.isForMainFrame()) lost("畫面載入失敗。請確認電腦開著、沒有睡眠，兩邊的 Tailscale 都有連線。");
            }

            @Override
            public void onReceivedHttpError(WebView v, WebResourceRequest r, WebResourceResponse e) {
                if (v == web && r.isForMainFrame()) lost("連到電腦了，但 AI協作討論室沒有開，或手機連線沒有打開。");
            }

            @Override
            public void onReceivedSslError(WebView v, SslErrorHandler h, SslError e) {
                h.cancel();   // 憑證不對就不連，不能讓使用者按掉
                if (v == web) lost("電腦的安全憑證不對，為了安全沒有連線。請確認手機的日期時間正確，再試一次。");
            }

            @Override
            public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
                if (v == web) { dropWeb(); lost("畫面被手機關掉了，請再連一次。"); }
                return true;
            }
        });
        w.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (picking != null) picking.onReceiveValue(null);
                picking = cb;
                Intent i = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                        .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
                try {
                    startActivityForResult(i, 1);
                } catch (ActivityNotFoundException e) {
                    picking = null;
                    return false;
                }
                return true;
            }
        });
        return w;
    }

    /** 網頁壞了。鎖著的時候不要蓋掉解鎖畫面，解鎖後會重新連。 */
    void lost(String why) {
        failed = true;
        if (open) broken(why);
    }

    @Override
    protected void onActivityResult(int req, int result, Intent data) {
        if (req != 1 || picking == null) return;
        Uri[] got = null;
        if (result == RESULT_OK && data != null) {
            ClipData many = data.getClipData();
            if (many != null) {
                got = new Uri[many.getItemCount()];
                for (int i = 0; i < got.length; i++) got[i] = many.getItemAt(i).getUri();
            } else if (data.getData() != null) got = new Uri[]{data.getData()};
        }
        picking.onReceiveValue(got);
        picking = null;
    }

    @Override
    public void onBackPressed() {
        if (panel != null && "options".equals(panel.getTag())) { show(null); return; }
        if (scan != null) { pairPage(""); return; }
        if (panel != null || web == null) { moveTaskToBack(true); return; }
        web.evaluateJavascript("window.phoneBack ? phoneBack() : false", r -> { if (!"true".equals(r)) moveTaskToBack(true); });
    }

    void go(Intent i) {
        try { startActivity(i); } catch (ActivityNotFoundException | SecurityException e) { /* 手機沒有能打開它的 App */ }
    }

    // ---------- 畫面 ----------
    static FrameLayout.LayoutParams fill() {
        return new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
    }

    int dp(int n) { return Math.round(n * getResources().getDisplayMetrics().density); }

    /** 換掉蓋在上面的畫面；null = 露出網頁。 */
    void show(View v) {
        if (scan != null) { scan.stop(); scan = null; setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED); }
        if (panel != null) root.removeView(panel);
        panel = v;
        if (web != null) web.setVisibility(v == null ? View.VISIBLE : View.INVISIBLE);
        if (v != null) root.addView(v, fill());
    }

    LinearLayout page(String title, String body, String tag) {
        LinearLayout p = new LinearLayout(this);
        p.setOrientation(LinearLayout.VERTICAL);
        p.setGravity(Gravity.CENTER_VERTICAL);
        p.setPadding(dp(24), dp(24), dp(24), dp(24));
        ScrollView s = new ScrollView(this);
        s.setFillViewport(true);
        s.setBackgroundColor(BG);
        s.addView(p);
        s.setTag(tag);
        show(s);
        text(p, title, 26, INK).setAccessibilityHeading(true);
        text(p, body, 16, SOFT);
        return p;
    }

    TextView text(LinearLayout p, String s, int size, int color) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(size);
        t.setTextColor(color);
        t.setLineSpacing(0, 1.3f);
        p.addView(t, row());
        return t;
    }

    EditText field(LinearLayout p, String hint, int type) {
        EditText e = new EditText(this);
        e.setHint(hint);
        e.setInputType(type);
        e.setSingleLine(true);
        e.setTextColor(INK);
        e.setHintTextColor(SOFT);
        e.setBackground(box(CARD));
        e.setPadding(dp(16), dp(14), dp(16), dp(14));
        p.addView(e, row());
        return e;
    }

    Button button(LinearLayout p, String s, boolean main, View.OnClickListener then) {
        Button b = new Button(this);
        b.setText(s);
        b.setTextSize(17);
        b.setAllCaps(false);
        b.setTextColor(main ? BG : INK);
        b.setBackground(box(main ? MARK : CARD));
        b.setOnClickListener(then);
        b.setMinHeight(dp(52));
        p.addView(b, row());
        return b;
    }

    GradientDrawable box(int color) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(14));
        return g;
    }

    LinearLayout.LayoutParams row() {
        LinearLayout.LayoutParams l = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        l.topMargin = dp(16);
        return l;
    }
}
