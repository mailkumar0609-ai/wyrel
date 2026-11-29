`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, en = 0, clr = 0; reg [3:0] ps = 0; reg [7:0] cmp = 0;
    reg [3:0] mp = 0; reg [7:0] mc = 0; reg mi = 0;
    wire [7:0] count; wire irq; integer errors = 0, i;
    timer dut(.clk(clk), .rst(rst), .en(en), .clr_irq(clr), .prescale(ps), .compare(cmp), .count(count), .irq(irq));
    always #5 clk = ~clk;
    initial begin
        for (i = 0; i < 400; i = i + 1) begin
            @(negedge clk);
            rst = (i < 2) || (i == 250); en = (i % 13 != 6); clr = (i % 37 == 20);
            ps = (i < 200) ? 4'd1 : 4'd0; cmp = (i < 200) ? 8'd5 : 8'd3;
            @(posedge clk); #1;
            if (rst) begin mp = 0; mc = 0; mi = 0; end
            else begin
                if (clr) mi = 0;
                if (en) begin
                    if (mp == ps) begin mp = 0; if (mc == cmp) begin mc = 0; mi = 1; end else mc = mc + 1; end
                    else mp = mp + 1;
                end
            end
            if (count !== mc || irq !== mi) errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
