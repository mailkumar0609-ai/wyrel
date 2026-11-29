`timescale 1ns/1ps
module tb;
    reg [7:0] req; reg [2:0] exp; wire [2:0] idx; wire valid;
    integer errors = 0, i, k;
    priority_enc dut(.req(req), .idx(idx), .valid(valid));
    initial begin
        for (i = 0; i < 256; i = i + 1) begin
            req = i; #1;
            exp = 0;
            for (k = 0; k < 8; k = k + 1) if (req[k]) exp = k;
            if (idx !== exp || valid !== (req != 0)) errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
