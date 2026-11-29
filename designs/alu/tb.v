`timescale 1ns/1ps
module tb;
    reg [7:0] a, b; reg [2:0] op; reg [7:0] exp;
    wire [7:0] y; wire zero;
    integer errors = 0, i;
    alu dut(.a(a), .b(b), .op(op), .y(y), .zero(zero));
    initial begin
        for (i = 0; i < 400; i = i + 1) begin
            a = $random; b = $random; op = i % 8;
            if (i < 16) begin a = i; b = i; end
            if (i >= 16 && i < 24) begin a = 8'd3; b = 8'd200; end
            #1;
            case (op)
                0: exp = a + b;  1: exp = a - b;  2: exp = a & b;  3: exp = a | b;
                4: exp = a ^ b;  5: exp = a << 1; 6: exp = a >> 1; 7: exp = (a < b) ? 8'd1 : 8'd0;
            endcase
            if (y !== exp || zero !== (exp == 8'd0)) errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
