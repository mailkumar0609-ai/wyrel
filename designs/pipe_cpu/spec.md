3-stage pipelined CPU with four 8-bit registers r0..r3 (visible as outputs) and a 16-entry instruction memory read combinationally through imem_addr/imem_data.

Instruction format (8 bits): op = instr[7:6], rd = instr[5:4], rs = instr[3:2], imm4 = instr[3:0].
- op 0  LI  rd, imm4 : rd = imm4 (zero-extended)
- op 1  ADD rd, rs   : rd = rd + rs (mod 256)
- op 2  SUB rd, rs   : rd = rd - rs (mod 256)
- op 3  BNZ rd, imm4 : if rd != 0, jump to address imm4

Pipeline, per rising edge:
- Fetch: imem_addr = pc. Each edge latches imem_data into the fetch register and sets pc = pc + 1 (wrapping at 16) with the latched instruction marked valid, unless a branch is taken that cycle.
- Execute: the valid instruction in the fetch register reads its operands (rd and rs) from the register file, with forwarding: if the instruction in the writeback stage writes the same register, its result is used instead. A taken BNZ (operand rd != 0) sets pc = imm4 and marks the instruction latched on the same edge invalid (one squashed slot, no other delay). Each valid instruction (including BNZ, taken or not) increments the 8-bit `retired` counter on that edge.
- Writeback: LI/ADD/SUB results are written to rd one edge after execute.

Synchronous reset: pc = 0, the fetch register is invalid, all registers and `retired` are 0. After reset the first instruction executes on the second edge.
