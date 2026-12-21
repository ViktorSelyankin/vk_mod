package local.vkmod;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.net.Uri;

// Android creates this private provider before Application.onCreate in the main process.
public final class Filters extends ContentProvider {
    static volatile SharedPreferences prefs;

    @Override public boolean onCreate() {
        prefs = getContext().getSharedPreferences("local.vkmod.feed", Context.MODE_PRIVATE);
        return true;
    }

    public static boolean ads() { return prefs == null || prefs.getBoolean("ads", true); }
    public static boolean groups() { return prefs == null || prefs.getBoolean("groups", true); }

    @Override public String getType(Uri uri) { return null; }
    @Override public Cursor query(Uri u, String[] p, String s, String[] a, String o) { return null; }
    @Override public Uri insert(Uri u, ContentValues v) { throw new UnsupportedOperationException(); }
    @Override public int delete(Uri u, String s, String[] a) { throw new UnsupportedOperationException(); }
    @Override public int update(Uri u, ContentValues v, String s, String[] a) {
        throw new UnsupportedOperationException();
    }
}
