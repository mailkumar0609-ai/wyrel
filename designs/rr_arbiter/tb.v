`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1; reg [3:0] req = 0;
    reg [1:0] ml, mi; reg [3:0] mg; reg mf;
    wire [3:0] grant; integer errors = 0, i, k;
    rr_arbiter dut(.clk(clk), .rst(rst), .req(req), .grant(grant));
    always #5 clk = ~clk;
    initial begin
        for (i = 0; i < 300; i = i + 1) begin
            @(negedge clk);
            rst = (i < 2) || (i == 200);
            req = (i < 40) ? 4'b1111 : $random;
            @(posedge clk); #1;
            if (rst) begin mg = 0; ml = 3; end
            else begin
                mf = 0; mg = 0;
                for (k = 1; k <= 4; k = k + 1) begin
                    mi = ml + k;
                    if (!mf && req[mi]) begin mf = 1; mg = 4'd1 << mi; end
                end
                if (mf) for (k = 0; k < 4; k = k + 1) if (mg[k]) ml = k;
            end
            if (grant !== mg) errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
