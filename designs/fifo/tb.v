`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, wr_en = 0, rd_en = 0;
    reg [7:0] din = 0;
    wire [7:0] dout; wire full, empty;
    integer errors = 0, i;
    fifo dut(.clk(clk), .rst(rst), .wr_en(wr_en), .rd_en(rd_en), .din(din), .dout(dout), .full(full), .empty(empty));
    always #5 clk = ~clk;
    initial begin
        @(posedge clk); #1; rst = 0;
        if (!empty || full) errors = errors + 1;
        wr_en = 1;
        for (i = 0; i < 4; i = i + 1) begin din = 8'hA0 + i; @(posedge clk); #1; end
        wr_en = 0;
        if (!full || empty) errors = errors + 1;
        wr_en = 1; din = 8'hFF; @(posedge clk); #1; wr_en = 0;  // write when full is ignored
        rd_en = 1;
        for (i = 0; i < 4; i = i + 1) begin
            @(posedge clk); #1;
            if (dout !== 8'hA0 + i) errors = errors + 1;
        end
        rd_en = 0;
        if (!empty || full) errors = errors + 1;
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
