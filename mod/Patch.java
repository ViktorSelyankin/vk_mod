import java.io.*;
import java.util.*;
import org.jf.dexlib2.*;
import org.jf.dexlib2.iface.*;
import org.jf.dexlib2.iface.instruction.*;
import org.jf.dexlib2.iface.reference.*;
import org.jf.dexlib2.builder.*;
import org.jf.dexlib2.builder.instruction.*;
import org.jf.dexlib2.immutable.*;
import org.jf.dexlib2.immutable.reference.*;
import org.jf.dexlib2.writer.pool.DexPool;
import static org.jf.dexlib2.Opcode.*;

public class Patch {
    static final String MOD="Lvkmod/Panel;";
    static final String DTO="Lcom/vk/api/generated/newsfeed/dto/NewsfeedNewsfeedItemDto$NewsfeedItem";
    // Each flag means "show". Check only the current DTO before normal dispatch.
    static final String[][] rules={
        {"AdsBlock","ads","ads"}, {"PromoButton","promo","promo_button"},
        {"FriendsRecommendBlock","friends","user_rec"},
        {"FriendsRecommendationsGroupsBlock","groups",null},
        {"RecommendedGroupsBlock","groups","recommended_groups"},
        {"RecommendedChannelsBlock","groups","recommended_channels"},
        {"RecommendedArtistsBlock","music","recommended_artists"},
        {"RecommendedAudiosBlock","music","recommended_audios"},
        {null,"music","recommended_playlists"},
        {"RecommendedAppBlock","apps","recommended_mini_app"},
        {null,"apps","recommended_games_carousel"},
        {"FeedShopsPostsBlock","shops","feed_shops_posts_block"},
        {null,"authors","authors_rec"}
    };
    static BuilderInstruction flag(String name,int reg){
        return new BuilderInstruction21c(SGET_BOOLEAN,reg,new ImmutableFieldReference(MOD,name,"Z"));
    }
    static final String APP="Lio/appmetrica/analytics/AppMetricaConfig$Builder;";
    static final String REPORT="Lio/appmetrica/analytics/ReporterConfig$Builder;";
    static final String TRACKER="Lcom/my/tracker/MyTracker;";
    static final String CONFIG="Lcom/my/tracker/MyTrackerConfig;";
    static final List<String> APP_FLAGS=List.of("withDataSendingEnabled","withAdvIdentifiersTracking",
        "withLocationTracking","withAppOpenTrackingEnabled","withSessionsAutoTrackingEnabled",
        "withRevenueAutoTrackingEnabled","withCrashReporting","withNativeCrashReporting","withAnrMonitoring");
    static final List<String> TRACK_FLAGS=List.of("setTrackingEnvironmentEnabled","setTrackingLaunchEnabled",
        "setTrackingLocationEnabled","setTrackingPreinstallEnabled","setTrackingPreinstallThirdPartyEnabled",
        "setAutotrackingPurchaseEnabled");
    static int hits;
    static Method edit(Method m){
        String cls=m.getDefiningClass(), name=m.getName();
        if(m.getImplementation()==null)return m;
        boolean main=cls.equals("Lcom/vkontakte/android/MainActivity;")&&name.equals("onPostResume");
        boolean app=cls.equals("Lcom/vkontakte/android/VKApplication;")&&name.equals("onCreate");
        boolean modern=cls.equals("Lxsna/dmh0;")&&name.equals("c");
        boolean legacy=cls.equals("Lcom/vk/dto/newsfeed/entries/a;")&&name.equals("a");
        boolean privacy=cls.equals("Lio/appmetrica/analytics/AppMetrica;")&&
            Arrays.asList("setAdvIdentifiersTracking","setDataSendingEnabled","setLocationTracking").contains(name);
        boolean builder=(cls.equals(APP)||cls.equals(REPORT))&&name.equals("build");
        boolean tracker=cls.equals(TRACKER)&&name.equals("initTracker");
        if(!(main||app||modern||legacy||privacy||builder||tracker))return m;
        MutableMethodImplementation code=new MutableMethodImplementation(m.getImplementation());
        int regs=code.getRegisterCount();
        List<BuilderInstruction> ins=code.getInstructions();
        if(main||app){
            if(!m.getParameterTypes().isEmpty()||regs>16)throw new IllegalStateException(name);
            code.addInstruction(main?1:0,new BuilderInstruction35c(INVOKE_STATIC,1,regs-1,0,0,0,0,
                new ImmutableMethodReference(MOD,"attach",Collections.singletonList("Ljava/lang/Object;"),"V")));
        }else if(builder||tracker){
            // Before build() or tracker startup, using only locals and the builder receiver.
            if(tracker ? regs!=6 || m.getParameterTypes().size()!=2 :
                         regs!=3 || !m.getParameterTypes().isEmpty())throw new IllegalStateException(cls);
            int i=0;
            if(tracker){
                code.addInstruction(i++,new BuilderInstruction35c(INVOKE_STATIC,0,0,0,0,0,0,
                    new ImmutableMethodReference(TRACKER,"getTrackerConfig",List.of(),CONFIG)));
                code.addInstruction(i++,new BuilderInstruction11x(MOVE_RESULT_OBJECT,0));
            }
            code.addInstruction(i++,new BuilderInstruction11n(CONST_4,1,0));
            String owner=tracker?CONFIG:cls;
            List<String> flags=tracker?TRACK_FLAGS:(cls.equals(APP)?APP_FLAGS:List.of("withDataSendingEnabled"));
            for(String flag:flags){
                code.addInstruction(i++,new BuilderInstruction35c(INVOKE_VIRTUAL,2,tracker?0:2,1,0,0,0,
                    new ImmutableMethodReference(owner,flag,List.of("Z"),owner)));
            }
        }else if(privacy){
            if(regs!=2||!m.getParameterTypes().toString().equals("[Z]"))throw new IllegalStateException(name);
            code.addInstruction(0,new BuilderInstruction11n(CONST_4,1,0));
        }else if(modern){
            if(regs!=137||ins.get(5).getOpcode()!=INSTANCE_OF)throw new IllegalStateException(cls);
            for(String[] r:rules)if(r[0]!=null){
                Label next=code.newLabelForIndex(5);
                int i=5;
                code.addInstruction(i++,new BuilderInstruction22c(INSTANCE_OF,2,1,new ImmutableTypeReference(DTO+r[0]+"Dto;")));
                code.addInstruction(i++,new BuilderInstruction21t(IF_EQZ,2,next));
                code.addInstruction(i++,flag(r[1],2));
                code.addInstruction(i++,new BuilderInstruction21t(IF_NEZ,2,next));
                code.addInstruction(i++,new BuilderInstruction11n(CONST_4,1,0));
                code.addInstruction(i,new BuilderInstruction11x(RETURN_OBJECT,1));
            }
        }else{
            // A false match already jumps to the unknown-entry handler. Preserve it.
            int changed=0;
            for(int i=ins.size()-1;i>=3;i--){
                if(ins.get(i).getOpcode()!=IF_NEZ||ins.get(i-1).getOpcode()!=MOVE_RESULT)continue;
                Opcode op=ins.get(i-3).getOpcode();
                if(op!=CONST_STRING&&op!=CONST_STRING_JUMBO)continue;
                String key=((StringReference)((ReferenceInstruction)ins.get(i-3)).getReference()).getString();
                for(String[] r:rules)if(key.equals(r[2])){
                    int reg=((OneRegisterInstruction)ins.get(i)).getRegisterA();
                    Label orig=code.newLabelForIndex(i);
                    code.addInstruction(i,flag(r[1],reg));
                    code.addInstruction(i,new BuilderInstruction21t(IF_EQZ,reg,orig));
                    changed++;
                }
            }
            if(changed!=12)throw new IllegalStateException("legacy count "+changed);
        }
        hits++;
        return new ImmutableMethod(cls,name,m.getParameters(),m.getReturnType(),m.getAccessFlags(),
            m.getAnnotations(),m.getHiddenApiRestrictions(),code);
    }
    public static void main(String[] args)throws Exception{
        for(String file:args){
            DexFile src=DexFileFactory.loadDexFile(new File(file),Opcodes.forApi(28));
            DexPool pool=new DexPool(src.getOpcodes());
            for(ClassDef c:src.getClasses()){
                String t=c.getType();
                if(Arrays.asList(APP,REPORT,TRACKER,"Lcom/vkontakte/android/MainActivity;","Lcom/vkontakte/android/VKApplication;",
                    "Lcom/vk/dto/newsfeed/entries/a;","Lxsna/dmh0;","Lio/appmetrica/analytics/AppMetrica;").contains(t)){
                    List<Method> methods=new ArrayList<>();
                    for(Method m:c.getMethods())methods.add(edit(m));
                    c=new ImmutableClassDef(t,c.getAccessFlags(),c.getSuperclass(),c.getInterfaces(),c.getSourceFile(),
                        c.getAnnotations(),c.getFields(),methods);
                }
                pool.internClass(c);
            }
            var store=new org.jf.dexlib2.writer.io.FileDataStore(new File(file+".new")); try {pool.writeTo(store);} finally {store.close();}
        }
        if(hits!=10)throw new IllegalStateException("hook count "+hits);
    }
}
