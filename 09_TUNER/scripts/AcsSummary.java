import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import ghidra.program.model.mem.*;
import java.io.*;
public class AcsSummary extends GhidraScript {
    @Override public void run() throws Exception {
        File out = new File(System.getProperty("acs.out", "acs_ghidra_summary.txt"));
        PrintWriter w = new PrintWriter(out);
        w.println("program: " + currentProgram.getName());
        w.println("language: " + currentProgram.getLanguageID());
        w.println("compiler: " + currentProgram.getCompilerSpec().getCompilerSpecID());
        Memory mem = currentProgram.getMemory();
        for (MemoryBlock b : mem.getBlocks()) {
            w.println("block: " + b.getName() + " " + b.getStart() + "-" + b.getEnd() + " size=" + b.getSize());
        }
        FunctionIterator it = currentProgram.getFunctionManager().getFunctions(true);
        int n = 0; while (it.hasNext()) { it.next(); n++; }
        w.println("functions: " + n);
        w.close();
    }
}
