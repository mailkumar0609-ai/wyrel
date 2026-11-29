`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, din = 0; reg [3:0] h = 0;
    reg [15:0] pat = 16'b1011011010110010;
    wire found; integer errors = 0, i;
    seq_detect dut(.clk(clk), .rst(rst), .din(din), .found(found));
    always #5 clk = ~clk;
    initial begin
        for (i = 0; i < 300; i = i + 1) begin
            @(negedge clk);
            rst = (i < 2) || (i == 150);
            din = (i >= 2 && i < 18) ? pat[17 - i] : $random;
            @(posedge clk); #1;
            if (rst) h = 0; else h = {h[2:0], din};
            if (found !== (h == 4'b1011)) errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
