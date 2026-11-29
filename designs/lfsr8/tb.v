`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, en = 0, load = 0; reg [7:0] seed = 0, m = 0;
    wire [7:0] q; integer errors = 0, i;
    lfsr8 dut(.clk(clk), .rst(rst), .en(en), .load(load), .seed(seed), .q(q));
    always #5 clk = ~clk;
    initial begin
        for (i = 0; i < 300; i = i + 1) begin
            @(negedge clk);
            rst = (i < 2) || (i == 200); load = (i == 100); seed = 8'hA7; en = (i % 9 != 4);
            @(posedge clk); #1;
            if (rst) m = 1; else if (load) m = seed; else if (en) m = {m[6:0], m[7] ^ m[5] ^ m[4] ^ m[3]};
            if (q !== m) errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
