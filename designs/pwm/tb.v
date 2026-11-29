`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1; reg [3:0] duty = 0; reg [3:0] mc = 0;
    wire out; integer errors = 0, i;
    pwm dut(.clk(clk), .rst(rst), .duty(duty), .out(out));
    always #5 clk = ~clk;
    initial begin
        for (i = 0; i < 260; i = i + 1) begin
            @(negedge clk);
            rst = (i < 2); duty = i / 16;
            @(posedge clk); #1;
            if (rst) mc = 0; else mc = mc + 1;
            if (out !== (mc < duty)) errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
