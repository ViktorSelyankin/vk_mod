package vkmod;

import android.app.*;
import android.content.*;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.view.*;
import android.widget.*;

public final class Panel {
    public static volatile boolean ads, promo, friends, groups, authors, music=true, apps=true, shops=true;
    private static final String[] keys={"ads","promo","shops","friends","groups","authors","music","apps"};
    private static final String[] titles={"Рекламные блоки","Промокнопки","Подборки магазинов","Возможные друзья",
        "Группы и каналы","Авторы в старой ленте","Музыкальные подборки","Приложения и игры"};
    private static final String TAG="vkmod.panel.63231";
    private static SharedPreferences prefs;
    private static void load(){
        ads=!prefs.getBoolean("ads",true);
        promo=!prefs.getBoolean("promo",true);
        friends=!prefs.getBoolean("friends",true);
        groups=!prefs.getBoolean("groups",true);
        authors=!prefs.getBoolean("authors",true);
        music=!prefs.getBoolean("music",false);
        apps=!prefs.getBoolean("apps",false);
        shops=!prefs.getBoolean("shops",false);
    }
    public static void attach(Object owner){
        try {
            Context c=(Context)owner;
            prefs=c.getSharedPreferences(TAG,Context.MODE_PRIVATE);
            load();
            if(owner instanceof Activity){
                Activity a=(Activity)owner;
                ViewGroup decor=(ViewGroup)a.getWindow().getDecorView();
                if(!a.isFinishing() && decor.findViewWithTag(TAG)==null)new Panel(a,decor);
            }
        } catch(RuntimeException ignored) { /* A locked profile may not yet expose preferences. */ }
    }
    final Activity a;
    final ViewGroup root;
    final View button;
    int ink,muted,accent;
    int dp(int v){return Math.round(v*a.getResources().getDisplayMetrics().density);}
    GradientDrawable bg(int color,int radius){
        GradientDrawable g=new GradientDrawable();
        g.setColor(color);g.setCornerRadius(dp(radius));return g;
    }
    Panel(Activity activity,ViewGroup parent){
        a=activity;root=parent;
        button=new View(a){
            final Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);
            protected void onDraw(Canvas c){
                c.scale(getWidth()/44f,getHeight()/44f);
                p.setColor(0xff3368db);c.drawCircle(22,22,22,p);
                p.setColor(Color.WHITE);
                Path face=new Path();face.moveTo(9,11);face.lineTo(22,16);face.lineTo(35,11);
                face.quadTo(35,33,22,35);face.quadTo(9,33,9,11);c.drawPath(face,p);
                p.setColor(0xff193978);
                for(int x:new int[]{17,27})c.drawCircle(x,22,3.3f,p);
                p.setColor(0xffffaa32);
                Path beak=new Path();beak.moveTo(19,27);beak.lineTo(25,27);beak.lineTo(22,31);c.drawPath(beak,p);
            }
        };
        button.setTag(TAG);button.setContentDescription("Настройки VK Mod");
        button.setOnClickListener(v->open());
        root.addView(button,new FrameLayout.LayoutParams(dp(44),dp(44),Gravity.TOP|Gravity.LEFT));
        button.bringToFront();
        root.addOnLayoutChangeListener((v,l,t,r,b,ol,ot,or,ob)->position());
        button.post(this::position);
        button.setOnTouchListener(new View.OnTouchListener(){
            float x,y,top; boolean dragged;
            public boolean onTouch(View v,MotionEvent e){
                switch(e.getActionMasked()){
                    case MotionEvent.ACTION_DOWN:
                        x=e.getRawX(); y=e.getRawY(); top=v.getY();dragged=false;return true;
                    case MotionEvent.ACTION_MOVE:
                        float dy=e.getRawY()-y;
                        if(Math.abs(dy)>dp(6)||Math.abs(e.getRawX()-x)>dp(6))dragged=true;
                        if(dragged){
                            v.setX(Math.max(0,Math.min(root.getWidth()-v.getWidth(),e.getRawX()-v.getWidth()/2)));
                            v.setY(Math.max(dp(50),Math.min(root.getHeight()-dp(115),top+dy)));
                        }
                        return true;
                    case MotionEvent.ACTION_UP:
                        if(!dragged)v.performClick();
                        else prefs.edit().putBoolean("left",v.getX()<root.getWidth()/2)
                            .putFloat("y",v.getY()/Math.max(1,root.getHeight())).apply();
                        position();return true;
                    default:position();return true;
                }
            }
        });
    }
    void position(){
        button.setX(prefs.getBoolean("left",false)?dp(8):Math.max(0,root.getWidth()-dp(52)));
        button.setY(Math.max(dp(50),Math.min(root.getHeight()-dp(115),prefs.getFloat("y",.69f)*root.getHeight())));
    }
    TextView text(String title,int size,int color){
        TextView t=new TextView(a);t.setText(title);t.setTextSize(size);t.setTextColor(color);
        t.setGravity(Gravity.CENTER_VERTICAL);return t;
    }
    void open(){
        boolean dark=prefs.getBoolean("dark",true);
        ink=dark?0xfff3f6ff:0xff172841;muted=dark?0xffbbc7dd:0xff495e78;
        accent=dark?0xff91b7ff:0xff2158bb;
        Dialog d=new Dialog(a,android.R.style.Theme_Holo_Light_Dialog_NoActionBar);
        ScrollView scroll=new ScrollView(a);
        LinearLayout page=new LinearLayout(a);page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(20),dp(16),dp(20),dp(20));
        scroll.addView(page);scroll.setBackground(bg(dark?0xff111c30:0xfff1f5fc,24));
        LinearLayout header=new LinearLayout(a);
        TextView title=text("VK Mod",25,ink);title.setTypeface(Typeface.DEFAULT_BOLD);
        header.addView(title,new LinearLayout.LayoutParams(0,dp(48),1));
        TextView done=text("Готово",16,accent);done.setOnClickListener(v->d.dismiss());done.setMinHeight(dp(48));
        header.addView(done);page.addView(header);
        page.addView(text("Включи то, что хочешь скрыть. Затем обнови ленту.",14,muted));
        LinearLayout box=null;
        for(int i=0;i<=keys.length;i++){
            boolean theme=i==keys.length;
            if(i==0||i==3||theme){
                TextView section=text(theme?"Оформление меню":i==0?"Реклама и покупки":"Рекомендации",14,accent);
                section.setPadding(0,dp(15),0,dp(7));page.addView(section);
                box=new LinearLayout(a);box.setOrientation(LinearLayout.VERTICAL);
                box.setBackground(bg(dark?0xff1e2d46:Color.WHITE,16));page.addView(box);
            }
            String key=theme?"dark":keys[i];
            Switch row=new Switch(d.getContext());row.setText(theme?"Тёмное меню":titles[i]);row.setTextColor(ink);
            row.setTextSize(15);row.setPadding(dp(13),dp(7),dp(13),dp(7));row.setMinHeight(dp(48));
            row.setSwitchPadding(dp(8));row.setChecked(prefs.getBoolean(key,theme||i<2||(i>=3&&i<=5)));
            row.setOnCheckedChangeListener((v,on)->{
                prefs.edit().putBoolean(key,on).apply();load();
                if(theme){d.dismiss();open();}
            });
            box.addView(row);
        }
        TextView hint=text("Кнопку с совой можно перетащить к любому краю.",13,muted);
        hint.setPadding(0,dp(16),0,0);page.addView(hint);
        d.setContentView(scroll);
        Window w=d.getWindow();w.setBackgroundDrawableResource(android.R.color.transparent);
        w.setGravity(Gravity.BOTTOM|Gravity.CENTER_HORIZONTAL);
        d.show();
        w.setLayout(Math.min(dp(480),root.getWidth()-dp(16)),(int)(root.getHeight()*.82));
    }
}
