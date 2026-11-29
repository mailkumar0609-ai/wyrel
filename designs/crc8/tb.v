`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, en = 0, din = 0; reg [7:0] m = 0;
    wire [7:0] crc; integer errors = 0, i;
    crc8 dut(.clk(clk), .rst(rst), .en(en), .din(din), .crc(crc));
    always #5 clk = ~clk;
    initial begin
        for (i = 0; i < 300; i = i + 1) begin
            @(negedge clk);
            rst = (i < 2) || (i == 150); en = (i % 11 != 5); din = $random;
            @(posedge clk); #1;
            if (rst) m = 0; else if (en) m = {m[6:0], 1'b0} ^ ((m[7] ^ din) ? 8'h07 : 8'h00);
            if (crc !== m) errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
