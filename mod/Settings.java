package local.vkmod;

import android.app.Activity;
import android.os.Bundle;
import android.graphics.drawable.GradientDrawable;
import android.widget.*;

public final class Settings extends Activity {
    private LinearLayout list;

    private int dp(int size) {
        return Math.round(size * getResources().getDisplayMetrics().density);
    }

    private void text(String title, int size, int color) {
        TextView view = new TextView(this);
        view.setText(title);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setPadding(0, dp(18), 0, dp(10));
        list.addView(view);
    }

    private void row(String title, String key, boolean checked) {
        Switch toggle = new Switch(this);
        toggle.setText(title);
        toggle.setTextColor(0xfff6f7fa);
        toggle.setTextSize(16);
        toggle.setSwitchPadding(dp(12));
        toggle.setPadding(dp(16), dp(18), dp(16), dp(18));
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(0xff20232b);
        bg.setCornerRadius(dp(14));
        toggle.setBackground(bg);
        toggle.setChecked(checked);
        toggle.setOnCheckedChangeListener((button, value) ->
            Filters.prefs.edit().putBoolean(key, value).apply());
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(8);
        list.addView(toggle, params);
    }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        requestWindowFeature(android.view.Window.FEATURE_NO_TITLE);
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(0xff101217);
        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        list.setPadding(dp(20), dp(32), dp(20), dp(32));
        scroll.addView(list);
        text("VK Mod", 30, 0xffffffff);
        text("Фильтры новостей", 18, 0xff92bdff);
        row("Скрывать рекламные блоки", "ads", Filters.ads());
        row("Скрывать рекомендации групп", "groups", Filters.groups());
        text("Обновите ленту, чтобы увидеть изменения. Эти настройки действуют только в новом обработчике новостей. В старом фильтры всегда включены.", 14, 0xffb4bdcb);
        setContentView(scroll);
    }
}
