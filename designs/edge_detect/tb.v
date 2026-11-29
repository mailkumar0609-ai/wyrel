`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, sig = 0; reg mprev = 0;
    wire rise, fall; integer errors = 0, i;
    edge_detect dut(.clk(clk), .rst(rst), .sig(sig), .rise(rise), .fall(fall));
    always #5 clk = ~clk;
    initial begin
        for (i = 0; i < 300; i = i + 1) begin
            @(negedge clk);
            rst = (i < 2); sig = $random; #1;
            if (i > 0 && (rise !== (sig & ~mprev) || fall !== (~sig & mprev))) errors = errors + 1;
            @(posedge clk); #1;
            mprev = rst ? 1'b0 : sig;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
