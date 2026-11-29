// 8 x 8-bit register file, 2 async read ports, 1 sync write port, r0 = 0
module regfile (
    input  wire       clk,
    input  wire       we,
    input  wire [2:0] waddr,
    input  wire [7:0] wdata,
    input  wire [2:0] raddr1,
    input  wire [2:0] raddr2,
    output wire [7:0] rdata1,
    output wire [7:0] rdata2
);
    reg [7:0] regs [0:7];
    integer k;
    initial for (k = 0; k < 8; k = k + 1) regs[k] = 8'd0;
    always @(posedge clk)
        if (we && waddr != 3'd0)
            regs[waddr] <= wdata;
    assign rdata1 = (raddr1 == 3'd0) ? 8'd0 : regs[raddr1];
    assign rdata2 = (raddr2 == 3'd0) ? 8'd0 : regs[raddr2];
endmodule
