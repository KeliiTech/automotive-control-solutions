import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import java.io.*;
public class CountCode extends GhidraScript {
    @Override public void run() throws Exception {
        Listing l = currentProgram.getListing();
        long ins = 0; InstructionIterator ii = l.getInstructions(true);
        while (ii.hasNext()) { ii.next(); ins++; if (ins > 2000000) break; }
        long dat = 0; DataIterator di = l.getDefinedData(true);
        while (di.hasNext()) { di.next(); dat++; if (dat > 2000000) break; }
        PrintWriter w = new PrintWriter(new File("acs_code_count.txt"));
        w.println("instructions: " + ins); w.println("defined data: " + dat); w.close();
    }
}
