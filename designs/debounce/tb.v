`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, noisy = 0, mc = 0; reg [2:0] mn = 0;
    wire clean; integer errors = 0, i;
    debounce dut(.clk(clk), .rst(rst), .noisy(noisy), .clean(clean));
    always #5 clk = ~clk;
    initial begin
        for (i = 0; i < 400; i = i + 1) begin
            @(negedge clk);
            rst = (i < 2) || (i == 300);
            if ($random % 5 == 0) noisy = ~noisy;
            @(posedge clk); #1;
            if (rst) begin mc = 0; mn = 0; end
            else if (noisy == mc) mn = 0;
            else if (mn == 3) begin mc = noisy; mn = 0; end
            else mn = mn + 1;
            if (clean !== mc) errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
