// UART receiver: 8N1, LSB first, samples mid-bit
module uart_rx #(parameter CLKS_PER_BIT = 4) (
    input  wire       clk,
    input  wire       rst,
    input  wire       rx,
    output reg  [7:0] data,
    output reg        valid
);
    localparam IDLE = 2'd0, START = 2'd1, DATA = 2'd2, STOP = 2'd3;
    reg [1:0] state;
    reg [7:0] cnt;
    reg [2:0] bit_idx;
    reg [7:0] sh;
    always @(posedge clk) begin
        if (rst) begin
            state <= IDLE; cnt <= 8'd0; bit_idx <= 3'd0; sh <= 8'd0; data <= 8'd0; valid <= 1'b0;
        end else begin
            valid <= 1'b0;
            case (state)
                IDLE:  if (!rx) begin state <= START; cnt <= 8'd0; end
                START: if (cnt == CLKS_PER_BIT / 2 - 1) begin
                           if (!rx) begin state <= DATA; cnt <= 8'd0; bit_idx <= 3'd0; end
                           else state <= IDLE;
                       end else cnt <= cnt + 8'd1;
                DATA:  if (cnt == CLKS_PER_BIT - 1) begin
                           cnt <= 8'd0;
                           sh  <= {rx, sh[7:1]};
                           if (bit_idx == 3'd7) state <= STOP;
                           else bit_idx <= bit_idx + 3'd1;
                       end else cnt <= cnt + 8'd1;
                STOP:  if (cnt == CLKS_PER_BIT - 1) begin
                           state <= IDLE; cnt <= 8'd0;
                           if (rx) begin data <= sh; valid <= 1'b1; end
                       end else cnt <= cnt + 8'd1;
            endcase
        end
    end
endmodule
