`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, load = 0, en = 0, dir = 0, sin = 0; reg [7:0] d = 0;
    wire [7:0] q; reg [7:0] m; integer errors = 0, i;
    shift_reg dut(.clk(clk), .rst(rst), .load(load), .en(en), .dir(dir), .sin(sin), .d(d), .q(q));
    always #5 clk = ~clk;
    initial begin
        for (i = 0; i < 300; i = i + 1) begin
            @(negedge clk);
            rst = (i < 2) || ($random % 50 == 0);
            load = ($random % 6 == 0); en = $random; dir = $random; sin = $random; d = $random;
            @(posedge clk); #1;
            if (rst) m = 8'd0; else if (load) m = d; else if (en) m = dir ? {m[6:0], sin} : {sin, m[7:1]};
            if (q !== m) errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
