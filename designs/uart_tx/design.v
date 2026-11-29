// UART transmitter: 1 start bit, 8 data bits LSB first, 1 stop bit
module uart_tx #(parameter CLKS_PER_BIT = 4) (
    input  wire       clk,
    input  wire       rst,
    input  wire       start,
    input  wire [7:0] data,
    output reg        tx,
    output wire       busy
);
    reg [3:0] bit_idx;
    reg [7:0] shreg;
    reg [7:0] clk_cnt;
    reg       active;
    assign busy = active;
    always @(posedge clk) begin
        if (rst) begin
            tx <= 1'b1; active <= 1'b0; bit_idx <= 4'd0; clk_cnt <= 8'd0; shreg <= 8'd0;
        end else if (!active) begin
            tx <= 1'b1;
            if (start) begin
                active <= 1'b1; shreg <= data; bit_idx <= 4'd0; clk_cnt <= 8'd0;
                tx <= 1'b0;
            end
        end else begin
            if (clk_cnt == CLKS_PER_BIT - 1) begin
                clk_cnt <= 8'd0;
                if (bit_idx == 4'd9) begin
                    active <= 1'b0;
                    tx <= 1'b1;
                end else begin
                    bit_idx <= bit_idx + 4'd1;
                    if (bit_idx < 4'd8) begin
                        tx <= shreg[0];
                        shreg <= shreg >> 1;
                    end else begin
                        tx <= 1'b1;
                    end
                end
            end else begin
                clk_cnt <= clk_cnt + 8'd1;
            end
        end
    end
endmodule
