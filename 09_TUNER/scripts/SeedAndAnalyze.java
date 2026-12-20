import ghidra.app.script.GhidraScript;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.program.model.address.*;
import ghidra.program.model.mem.*;
import ghidra.app.services.*;
import ghidra.framework.options.*;
import java.io.*;
public class SeedAndAnalyze extends GhidraScript {
    @Override public void run() throws Exception {
        Memory mem = currentProgram.getMemory();
        byte[] hdr = new byte[8];
        mem.getBytes(toAddr(0), hdr);
        long boot = ((hdr[4]&0xffL)<<24)|((hdr[5]&0xffL)<<16)|((hdr[6]&0xffL)<<8)|(hdr[7]&0xffL);
        println("boot vector candidate: 0x" + Long.toHexString(boot));
        AddressSet seeds = new AddressSet();
        seeds.add(toAddr(0));
        if (boot > 0 && boot < 0x400000) seeds.add(toAddr(boot));
        seeds.add(toAddr(0x20000));
        DisassembleCommand cmd = new DisassembleCommand(seeds, null, true);
        cmd.applyTo(currentProgram, monitor);
        createFunction(toAddr(0), "reset_entry");
        if (boot > 0 && boot < 0x400000) createFunction(toAddr(boot), "boot_entry");
        AutoAnalysisManager mgr = AutoAnalysisManager.getAnalysisManager(currentProgram);
        mgr.reAnalyzeAll(monitor);
        File out = new File("acs_ghidra_summary2.txt");
        PrintWriter w = new PrintWriter(out);
        w.println("language: " + currentProgram.getLanguageID());
        int n = 0; java.util.Iterator<ghidra.program.model.listing.Function> it =
            currentProgram.getFunctionManager().getFunctions(true);
        while (it.hasNext()) { it.next(); n++; }
        w.println("functions after seeding: " + n);
        w.close();
    }
}
