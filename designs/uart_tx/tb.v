`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, start = 0; reg [7:0] data = 0; reg [7:0] got;
    wire tx, busy; integer errors = 0, n, b;
    uart_tx #(.CLKS_PER_BIT(4)) dut(.clk(clk), .rst(rst), .start(start), .data(data), .tx(tx), .busy(busy));
    always #5 clk = ~clk;
    initial begin
        repeat (2) @(posedge clk); #1 rst = 0;
        @(posedge clk); #1;
        if (tx !== 1'b1 || busy !== 1'b0) errors = errors + 1;
        for (n = 0; n < 6; n = n + 1) begin
            data = (n == 0) ? 8'hA5 : (n == 1) ? 8'h00 : (n == 2) ? 8'hFF : $random;
            start = 1; @(posedge clk); #1; start = 0;
            repeat (2) @(posedge clk); #1;
            if (tx !== 1'b0 || busy !== 1'b1) errors = errors + 1;
            for (b = 0; b < 8; b = b + 1) begin
                repeat (4) @(posedge clk); #1;
                got[b] = tx;
            end
            if (got !== data) errors = errors + 1;
            repeat (4) @(posedge clk); #1;
            if (tx !== 1'b1) errors = errors + 1;
            repeat (4) @(posedge clk); #1;
            if (busy !== 1'b0 || tx !== 1'b1) errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
