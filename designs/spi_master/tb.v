`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, start = 0; reg [7:0] tx = 0, s_tx = 0, s_rx = 0, s_exp = 0;
    wire sclk, mosi, cs_n, done; wire [7:0] rx; wire miso = s_tx[7];
    integer errors = 0, t, cyc;
    spi_master dut(.clk(clk), .rst(rst), .start(start), .tx_data(tx), .miso(miso), .sclk(sclk), .mosi(mosi), .cs_n(cs_n), .rx_data(rx), .done(done));
    always #5 clk = ~clk;
    always @(posedge sclk) if (!cs_n) s_rx <= {s_rx[6:0], mosi};
    always @(negedge sclk) if (!cs_n) s_tx <= {s_tx[6:0], 1'b0};
    initial begin
        repeat (2) @(posedge clk); #1 rst = 0;
        @(posedge clk); #1;
        if (cs_n !== 1'b1 || sclk !== 1'b0) errors = errors + 1;
        for (t = 0; t < 12; t = t + 1) begin
            tx = (t == 0) ? 8'hA5 : $random; s_exp = (t == 0) ? 8'h3C : $random; s_tx = s_exp;
            start = 1; @(posedge clk); #1; start = 0; cyc = 0;
            if (cs_n !== 1'b0) errors = errors + 1;
            while (done !== 1'b1 && cyc < 40) begin @(posedge clk); #1; cyc = cyc + 1; end
            if (cyc != 16 || rx !== s_exp || s_rx !== tx || cs_n !== 1'b1 || sclk !== 1'b0) errors = errors + 1;
            @(posedge clk); #1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
