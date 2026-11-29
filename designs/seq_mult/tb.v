`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, start = 0; reg [7:0] a = 0, b = 0;
    wire [15:0] p; wire done, busy; integer errors = 0, t, cyc;
    seq_mult dut(.clk(clk), .rst(rst), .start(start), .a(a), .b(b), .p(p), .done(done), .busy(busy));
    always #5 clk = ~clk;
    initial begin
        repeat (2) @(posedge clk); #1 rst = 0;
        for (t = 0; t < 30; t = t + 1) begin
            a = (t == 0) ? 0 : (t == 1) ? 255 : $random; b = (t == 1) ? 255 : (t == 2) ? 1 : $random;
            start = 1; @(posedge clk); #1; start = 0; cyc = 0;
            if (busy !== 1'b1) errors = errors + 1;
            while (done !== 1'b1 && cyc < 20) begin @(posedge clk); #1; cyc = cyc + 1; end
            if (cyc != 8 || p !== a * b || busy !== 1'b0) errors = errors + 1;
            @(posedge clk); #1;
            if (done !== 1'b0) errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
