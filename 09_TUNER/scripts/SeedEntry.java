import ghidra.app.script.GhidraScript;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.program.model.address.*;
import ghidra.program.model.mem.*;
public class SeedEntry extends GhidraScript {
    @Override public void run() throws Exception {
        Memory mem = currentProgram.getMemory();
        byte[] hdr = new byte[8];
        mem.getBytes(toAddr(0), hdr);
        long boot = ((hdr[4]&0xffL)<<24)|((hdr[5]&0xffL)<<16)|((hdr[6]&0xffL)<<8)|(hdr[7]&0xffL);
        println("ACS seed: boot vector candidate 0x" + Long.toHexString(boot));
        currentProgram.getSymbolTable().addExternalEntryPoint(toAddr(0));
        AddressSet seeds = new AddressSet();
        seeds.add(toAddr(0));
        if (boot > 0 && boot < 0x400000) {
            seeds.add(toAddr(boot));
            currentProgram.getSymbolTable().addExternalEntryPoint(toAddr(boot));
        }
        new DisassembleCommand(seeds, null, true).applyTo(currentProgram, monitor);
    }
}
