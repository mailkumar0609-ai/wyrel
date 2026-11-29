// 8-line interrupt controller with memory-mapped registers
//   0x10 MASK    (rw)  1 = line enabled
//   0x14 PENDING (rw1c) latched rising edges; writing 1 clears a bit
//   0x18 CTRL    (rw)  bit0 = global enable
//   0x1C STATUS  (ro)  pending & mask
module intr_ctrl (
    input  wire       clk,
    input  wire       rst,
    input  wire [7:0] irq_in,
    input  wire       wr_en,
    input  wire [7:0] addr,
    input  wire [7:0] wdata,
    output reg  [7:0] rdata,
    output wire       irq_out,
    output reg  [2:0] irq_id
);
    reg [7:0] mask, pending, prev;
    reg       gen;
    wire [7:0] active = pending & mask;
    integer k;
    always @(*) begin
        irq_id = 3'd0;
        for (k = 7; k >= 0; k = k - 1)
            if (active[k]) irq_id = k;      // lowest index has highest priority
    end
    assign irq_out = gen && (active != 8'h00);
    always @(*) begin
        case (addr)
            8'h10:   rdata = mask;
            8'h14:   rdata = pending;
            8'h18:   rdata = {7'd0, gen};
            8'h1C:   rdata = active;
            default: rdata = 8'h00;
        endcase
    end
    always @(posedge clk) begin
        if (rst) begin
            mask <= 8'h00; pending <= 8'h00; gen <= 1'b0; prev <= 8'h00;
        end else begin
            prev    <= irq_in;
            pending <= (pending | (irq_in & ~prev)) & ~((wr_en && addr == 8'h14) ? wdata : 8'h00);
            if (wr_en && addr == 8'h10) mask <= wdata;
            if (wr_en && addr == 8'h18) gen  <= wdata[0];
        end
    end
endmodule
