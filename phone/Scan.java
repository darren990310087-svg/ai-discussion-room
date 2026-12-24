package tw.local.aidiscuss;

import android.content.Context;
import android.graphics.SurfaceTexture;
import android.hardware.Camera;
import android.os.Handler;
import android.os.HandlerThread;
import android.view.Gravity;
import android.view.TextureView;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import com.google.zxing.Binarizer;
import com.google.zxing.BinaryBitmap;
import com.google.zxing.PlanarYUVLuminanceSource;
import com.google.zxing.ReaderException;
import com.google.zxing.common.GlobalHistogramBinarizer;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.io.IOException;
import java.util.function.Consumer;
import java.util.regex.Pattern;

/** 用相機掃 QR 碼的畫面。辨識在手機上做，畫面不會存下來，也不會送出去。用舊的 Camera：一樣能用，程式少很多。 */
@SuppressWarnings("deprecation")
class Scan extends FrameLayout implements TextureView.SurfaceTextureListener {
    /** 電腦上配對用的 QR 碼：1 = 電腦的位置，3 = 配對碼。 */
    static final Pattern LINK = Pattern.compile("https://(" + MainActivity.HOST.pattern() + "):8443/pair\\.html#(\\d{8})");

    final TextureView view;
    final Consumer<String> got;   // 掃到的文字；null = 相機打不開
    final int turned;             // 手機現在轉了幾度
    final HandlerThread thread = new HandlerThread("scan");
    final Handler on;             // 相機的事都在這條執行緒上做，不會卡住畫面
    Camera cam;
    int w, h;
    volatile boolean done;

    Scan(Context x, int turned, Consumer<String> got) {
        super(x);
        this.turned = turned;
        this.got = got;
        thread.start();
        on = new Handler(thread.getLooper());
        view = new TextureView(x);
        view.setSurfaceTextureListener(this);
        addView(view, MainActivity.fill());
    }

    void stop() {
        if (done) return;
        done = true;
        on.post(this::close);
        thread.quitSafely();   // 排好的事做完才結束
    }

    void close() {
        if (cam != null) cam.release();
        cam = null;
    }

    void open(SurfaceTexture to) {
        if (done) return;
        try {
            Camera.CameraInfo info = new Camera.CameraInfo();
            int id = 0, all = Camera.getNumberOfCameras();
            while (id < all) {
                Camera.getCameraInfo(id, info);
                if (info.facing == Camera.CameraInfo.CAMERA_FACING_BACK) break;
                id++;
            }
            if (id == all) throw new IOException("沒有後鏡頭");
            cam = Camera.open(id);
            int turn = (info.orientation - turned + 360) % 360;
            Camera.Parameters p = cam.getParameters();
            Camera.Size best = null;   // 最接近 1280×720：夠清楚，辨識也快
            for (Camera.Size s : p.getSupportedPreviewSizes())
                if (best == null || Math.abs(s.width * s.height - 921_600) < Math.abs(best.width * best.height - 921_600)) best = s;
            w = best.width;
            h = best.height;
            p.setPreviewSize(w, h);
            if (p.getSupportedFocusModes().contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE)) p.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
            cam.setParameters(p);
            cam.setDisplayOrientation(turn);
            cam.setPreviewTexture(to);
            cam.startPreview();
            post(() -> fit(turn % 180 == 0 ? (float) h / w : (float) w / h));
            cam.setOneShotPreviewCallback(this::frame);
        } catch (IOException | RuntimeException e) {   // 相機正在被別的 App 使用、或被手機管理員關掉
            close();
            tell(null);
        }
    }

    /** 照相機的比例放大到填滿，多的裁掉，畫面才不會變形。 */
    void fit(float tall) {
        int a = getWidth(), b = Math.round(a * tall);
        if (b < getHeight()) { b = getHeight(); a = Math.round(b / tall); }
        view.setLayoutParams(new FrameLayout.LayoutParams(a, b, Gravity.CENTER));
    }

    void frame(byte[] data, Camera c) {
        if (done) return;
        String t = read(data, w, h);
        if (t != null) tell(t);
        c.setOneShotPreviewCallback(this::frame);   // 看完一張才拿下一張
    }

    void tell(String t) {
        post(() -> { if (!done) got.accept(t); });
    }

    /** 相機的一張畫面 → QR 碼的文字；沒有就回傳 null。 */
    static String read(byte[] data, int w, int h) {
        PlanarYUVLuminanceSource all = new PlanarYUVLuminanceSource(data, w, h, 0, 0, w, h, false);
        for (Binarizer b : new Binarizer[]{new GlobalHistogramBinarizer(all), new HybridBinarizer(all)}) {   // 前一種對螢幕上的比較準，後一種不怕光線不均勻
            try {
                return new QRCodeReader().decode(new BinaryBitmap(b)).getText();
            } catch (ReaderException | RuntimeException e) { /* 沒掃到。畫面很亂時 ZXing 偶爾會算到界線外，也當成沒掃到 */ }
        }
        return null;
    }

    @Override
    public void onSurfaceTextureAvailable(SurfaceTexture t, int a, int b) { on.post(() -> open(t)); }

    @Override
    public boolean onSurfaceTextureDestroyed(SurfaceTexture t) {
        stop();
        return true;
    }

    @Override
    public void onSurfaceTextureSizeChanged(SurfaceTexture t, int a, int b) { }

    @Override
    public void onSurfaceTextureUpdated(SurfaceTexture t) { }
}
