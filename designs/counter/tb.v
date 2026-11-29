`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, en = 0;
    wire [3:0] count;
    integer errors = 0, i;
    reg [3:0] expected;
    counter dut(.clk(clk), .rst(rst), .en(en), .count(count));
    always #5 clk = ~clk;
    initial begin
        @(posedge clk); #1;
        if (count !== 4'd0) errors = errors + 1;
        rst = 0; en = 1; expected = 0;
        for (i = 0; i < 20; i = i + 1) begin
            @(posedge clk); #1; expected = expected + 1;
            if (count !== expected) errors = errors + 1;
        end
        en = 0; @(posedge clk); #1;
        if (count !== expected) errors = errors + 1;
        rst = 1; @(posedge clk); #1;
        if (count !== 4'd0) errors = errors + 1;
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
