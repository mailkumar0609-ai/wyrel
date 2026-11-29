`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, push = 0, pop = 0; reg [7:0] din = 0;
    reg [7:0] m [0:3]; integer msp = 0, errors = 0, i;
    wire [7:0] top; wire full, empty;
    stack dut(.clk(clk), .rst(rst), .push(push), .pop(pop), .din(din), .top(top), .full(full), .empty(empty));
    always #5 clk = ~clk;
    initial begin
        for (i = 0; i < 300; i = i + 1) begin
            @(negedge clk);
            rst = (i < 2) || (i == 200);
            push = (i < 8) ? 1 : $random; pop = (i >= 8 && i < 14) ? 1 : $random; din = $random;
            @(posedge clk); #1;
            if (rst) msp = 0;
            else if (push && msp < 4) begin m[msp] = din; msp = msp + 1; end
            else if (pop && msp > 0) msp = msp - 1;
            if (empty !== (msp == 0) || full !== (msp == 4) || (msp > 0 && top !== m[msp - 1]) || (msp == 0 && top !== 0))
                errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
