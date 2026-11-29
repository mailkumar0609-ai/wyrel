8-line interrupt controller. All registers update on rising clock edges; synchronous reset clears MASK, PENDING, CTRL and the edge-detect history.
Edge detection: irq_in is sampled into a history register every edge (reset value 0). On an edge where irq_in[i] is 1 and the history bit i is 0, PENDING[i] is set (so a line that is already high when reset is released counts as a rising edge).
Registers (rdata is combinational from addr and shows the current register value, so a write becomes visible only after the edge that performs it):
- 0x10 MASK (read/write): 1 = line enabled.
- 0x14 PENDING (read; write-1-to-clear): writing data clears the bits set in data. If a clear and a new rising edge hit the same bit on the same edge, the clear wins (the bit ends up 0).
- 0x18 CTRL (read/write): bit 0 = global enable; reads {7'b0, enable}.
- 0x1C STATUS (read-only): PENDING & MASK.
- Any other address reads 0.
Outputs (combinational): irq_out = global enable AND (STATUS != 0). irq_id = index of the lowest set bit of STATUS (0 when STATUS is 0).
