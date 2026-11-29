`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, start = 0; reg [7:0] x = 0, y = 1;
    wire [7:0] qo, ro; wire done; integer errors = 0, t, cyc;
    seq_div dut(.clk(clk), .rst(rst), .start(start), .dividend(x), .divisor(y), .quotient(qo), .remainder(ro), .done(done));
    always #5 clk = ~clk;
    initial begin
        repeat (2) @(posedge clk); #1 rst = 0;
        for (t = 0; t < 30; t = t + 1) begin
            x = (t == 0) ? 255 : $random; y = (t == 0) ? 1 : (t == 1) ? 255 : $random;
            if (y == 0) y = 7;
            start = 1; @(posedge clk); #1; start = 0; cyc = 0;
            while (done !== 1'b1 && cyc < 20) begin @(posedge clk); #1; cyc = cyc + 1; end
            if (cyc != 8 || qo !== x / y || ro !== x % y) errors = errors + 1;
            @(posedge clk); #1;
            if (done !== 1'b0) errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
