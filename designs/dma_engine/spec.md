DMA engine with a register interface and an internal 64-byte memory.

Memory: 64 x 8 bits, initial contents mem[k] = (7*k + 3) mod 256, not cleared by reset. dbg_data = mem[dbg_addr] (combinational, for observation).

Registers (rdata is combinational from addr; writes happen on the rising edge when wr_en=1):
- 0x00 SRC, 0x01 DST, 0x02 LEN: 6-bit values (upper bits of wdata ignored; read back with 2 leading zeros). Writes to these are ignored while busy.
- 0x03 CTRL: writing bit0=1 requests a start; bit1 sets/clears irq_en (every write to 0x03 updates irq_en, even while busy). Reads as {6'b0, irq_en, 1'b0}.
- 0x04 STATUS: reads {5'b0, err, done, busy}. Writing 1 to bit1 clears done, writing 1 to bit2 clears err (setting has priority over clearing in the same cycle).
- Any other address reads 0x00.

Start: a start request while busy is ignored. Otherwise, on the edge accepting the CTRL write, the request is checked using the current SRC, DST and LEN. If LEN==0, LEN>32, SRC+LEN>64 or DST+LEN>64, no transfer happens and err becomes 1 one edge after the accepting edge. Otherwise busy becomes 1 on that same edge.

Transfer: bytes are copied in increasing address order, k = 0 .. LEN-1, two cycles per byte. On the first edge after busy rises, mem[SRC+k] is captured into a buffer; on the next edge the buffer is written to mem[DST+k]. So byte k is written on edge 2k+2 counted from the accepting edge (overlapping regions copy forward, byte by byte). On the edge that writes the last byte, busy falls; done becomes 1 one edge later.

irq = irq_en AND (done OR err). Synchronous reset clears all registers, status and the transfer state (not the memory).
