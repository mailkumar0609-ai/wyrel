`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, rx = 1; reg [7:0] got = 0, v = 0; integer errors = 0, nvalid = 0, t, j;
    wire [7:0] data; wire valid;
    uart_rx #(.CLKS_PER_BIT(4)) dut(.clk(clk), .rst(rst), .rx(rx), .data(data), .valid(valid));
    always #5 clk = ~clk;
    always @(posedge clk) begin #1; if (valid) begin got = data; nvalid = nvalid + 1; end end
    task send(input [7:0] b); begin
        rx = 0; repeat (4) @(negedge clk);
        for (j = 0; j < 8; j = j + 1) begin rx = b[j]; repeat (4) @(negedge clk); end
        rx = 1; repeat (4) @(negedge clk);
    end endtask
    initial begin
        repeat (2) @(negedge clk); rst = 0; repeat (3) @(negedge clk);
        rx = 0; @(negedge clk); rx = 1; repeat (8) @(negedge clk);     // glitch: must be ignored
        if (nvalid != 0) errors = errors + 1;
        for (t = 0; t < 8; t = t + 1) begin
            v = (t == 0) ? 8'hA5 : (t == 1) ? 8'h00 : (t == 2) ? 8'hFF : $random;
            send(v); repeat (3) @(negedge clk);
            if (nvalid != t + 1 || got !== v) errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
