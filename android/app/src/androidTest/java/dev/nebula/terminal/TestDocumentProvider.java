package dev.nebula.terminal;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import java.io.File;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

/** Test-only, private, read-only document with no user content. */
public final class TestDocumentProvider extends ContentProvider {
    @Override public boolean onCreate() { return true; }
    @Override public String getType(Uri uri) { return "text/plain"; }
    @Override public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        if (!TestDocumentGrant.DOCUMENT.equals(uri) || !"r".equals(mode))
            throw new FileNotFoundException();
        File file = new File(getContext().getCacheDir(), "fixture.txt");
        try {
            Files.write(file.toPath(), "ejemplo · 日本 · 🦀".getBytes(StandardCharsets.UTF_8));
        } catch (IOException err) {
            throw new FileNotFoundException(err.getMessage());
        }
        return ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY);
    }
    @Override public Cursor query(Uri uri, String[] fields, String selection, String[] args, String sort) { return null; }
    @Override public int delete(Uri uri, String where, String[] args) { return 0; }
    @Override public int update(Uri uri, ContentValues values, String where, String[] args) { return 0; }
    @Override public Uri insert(Uri uri, ContentValues values) { return null; }
}
