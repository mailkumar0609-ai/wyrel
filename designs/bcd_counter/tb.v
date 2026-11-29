`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, en = 0; reg [3:0] md = 0;
    wire [3:0] digit; wire carry; integer errors = 0, i;
    bcd_counter dut(.clk(clk), .rst(rst), .en(en), .digit(digit), .carry(carry));
    always #5 clk = ~clk;
    initial begin
        for (i = 0; i < 200; i = i + 1) begin
            @(negedge clk);
            rst = (i < 2) || (i == 120); en = (i % 5 != 2); #1;
            if (i > 2 && carry !== (en && md == 9)) errors = errors + 1;
            @(posedge clk); #1;
            if (rst) md = 0; else if (en) md = (md == 9) ? 0 : md + 1;
            if (digit !== md) errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
