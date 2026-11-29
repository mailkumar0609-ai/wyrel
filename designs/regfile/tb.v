`timescale 1ns/1ps
module tb;
    reg clk = 0, we = 0; reg [2:0] waddr = 0, raddr1 = 0, raddr2 = 0; reg [7:0] wdata = 0;
    wire [7:0] rdata1, rdata2; reg [7:0] m [0:7]; integer errors = 0, i;
    regfile dut(.clk(clk), .we(we), .waddr(waddr), .wdata(wdata), .raddr1(raddr1), .raddr2(raddr2), .rdata1(rdata1), .rdata2(rdata2));
    always #5 clk = ~clk;
    initial begin
        for (i = 0; i < 8; i = i + 1) m[i] = 0;
        for (i = 0; i < 300; i = i + 1) begin
            @(negedge clk);
            we = (i < 16) ? 1 : $random; waddr = (i < 16) ? i % 8 : $random; wdata = $random;
            raddr1 = $random; raddr2 = i % 8; #1;
            if (rdata1 !== m[raddr1] || rdata2 !== m[raddr2]) errors = errors + 1;
            @(posedge clk); #1;
            if (we && waddr != 0) m[waddr] = wdata;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
