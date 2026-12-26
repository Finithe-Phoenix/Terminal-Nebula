package dev.nebula.terminal;

import android.app.Activity;
import android.content.Intent;
import android.os.SystemClock;
import android.util.Log;

// Test APK, separate process. No dependency on classes in the target APK.
// The start timestamp excludes adb and driver startup on the host.
public final class LaunchDriver extends Activity {
    private boolean sent;

    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (!focused || sent) return;
        sent = true;
        // Allow the target to reach onStop before timing its return.
        getWindow().getDecorView().postDelayed(() -> {
            int sample = getIntent().getIntExtra("sample", -1);
            if (sample < 0 || !hasWindowFocus()) {
                finish();
                return;
            }
            Intent open = new Intent(Intent.ACTION_MAIN)
                .setClassName("dev.nebula.terminal.benchmark", "dev.nebula.terminal.MainActivity")
                .addCategory(Intent.CATEGORY_LAUNCHER)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                .putExtra("sample", sample)
                .putExtra("serial", getIntent().getBooleanExtra("serial", false));
            long start = SystemClock.elapsedRealtimeNanos();
            startActivity(open);
            Log.i("NebLaunch", "start " + sample + " " + start);
            finish();
        }, 800);
    }
}
