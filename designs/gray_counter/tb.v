`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, en = 0; reg [3:0] mb = 0;
    wire [3:0] gray; integer errors = 0, i;
    gray_counter dut(.clk(clk), .rst(rst), .en(en), .gray(gray));
    always #5 clk = ~clk;
    initial begin
        for (i = 0; i < 120; i = i + 1) begin
            @(negedge clk);
            rst = (i < 2) || (i == 70); en = (i % 7 != 3);
            @(posedge clk); #1;
            if (rst) mb = 0; else if (en) mb = mb + 1;
            if (gray !== (mb ^ (mb >> 1))) errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
