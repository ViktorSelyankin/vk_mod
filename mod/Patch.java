import java.io.File;
import java.util.*;
import org.jf.dexlib2.*;
import org.jf.dexlib2.builder.*;
import org.jf.dexlib2.builder.instruction.*;
import org.jf.dexlib2.dexbacked.instruction.DexBackedInstruction;
import org.jf.dexlib2.iface.*;
import org.jf.dexlib2.iface.instruction.*;
import org.jf.dexlib2.immutable.reference.ImmutableMethodReference;
import org.jf.dexlib2.rewriter.*;

public class Patch {
    public static void main(String[] args) throws Exception {
        Map<Integer,String> targets = Map.of(Integer.parseInt(args[2]), "ads",
                                            Integer.parseInt(args[3]), "groups");
        DexFile src = DexFileFactory.loadDexFile(new File(args[0]), null);
        Set<Integer> seen = new HashSet<>();
        DexRewriter rw = new DexRewriter(new RewriterModule() {
            @Override public Rewriter<MethodImplementation> getMethodImplementationRewriter(Rewriters r) {
                return code -> {
                    MutableMethodImplementation out = null;
                    int index = 0;
                    for (Instruction ins : code.getInstructions()) {
                        int pos = ((DexBackedInstruction) ins).instructionStart;
                        String key = targets.get(pos);
                        if (key != null) {
                            if (ins.getOpcode() != Opcode.IGET_OBJECT ||
                                ((TwoRegisterInstruction) ins).getRegisterA() != 2 ||
                                ((TwoRegisterInstruction) ins).getRegisterB() == 2)
                                throw new IllegalStateException(key);
                            if (out == null) out = new MutableMethodImplementation(code);
                            // v2 is overwritten by the original iget-object. Keep inbound labels
                            // on the invoke and restore the original read on the disabled path.
                            BuilderInstruction read = out.getInstructions().get(index);
                            out.replaceInstruction(index++, new BuilderInstruction35c(Opcode.INVOKE_STATIC,
                                0,0,0,0,0,0, new ImmutableMethodReference("Llocal/vkmod/Filters;",key,List.of(),"Z")));
                            out.addInstruction(index++, new BuilderInstruction11x(Opcode.MOVE_RESULT,2));
                            out.addInstruction(index++, new BuilderInstruction11n(Opcode.CONST_4,2,0));
                            out.addInstruction(index++, new BuilderInstruction11x(Opcode.RETURN_OBJECT,2));
                            out.addInstruction(index, read);
                            Label resume = out.newLabelForIndex(index);
                            out.addInstruction(index - 2, new BuilderInstruction21t(Opcode.IF_EQZ,2,resume));
                            index++;
                            seen.add(pos);
                        }
                        index++;
                    }
                    return out == null ? code : out;
                };
            }
        });
        DexFileFactory.writeDexFile(args[1], rw.getDexFileRewriter().rewrite(src));
        if (!seen.equals(targets.keySet())) throw new IllegalStateException("Missing feed hooks");
    }
}
