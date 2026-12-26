package dev.nebula.terminal;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;

/** Runs under the test APK UID, without the target APK's Kotlin runtime. */
public final class TestDocumentGrant extends BroadcastReceiver {
    static final Uri DOCUMENT = Uri.parse("content://dev.nebula.terminal.debug.test.document/item");
    private static final String TARGET = "dev.nebula.terminal.debug";

    @Override public void onReceive(Context context, Intent intent) {
        int flags = Intent.FLAG_GRANT_READ_URI_PERMISSION;
        if ("grant".equals(intent.getAction())) {
            context.grantUriPermission(TARGET, DOCUMENT, flags);
        } else if ("revoke".equals(intent.getAction())) {
            context.revokeUriPermission(TARGET, DOCUMENT, flags);
        }
    }
}
