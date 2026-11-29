// Delayed pulse generator with width and hold-off
module pulse_gen (
    input  wire       clk,
    input  wire       rst,
    input  wire       trig,
    input  wire [3:0] delay,
    input  wire [3:0] width,
    input  wire [3:0] holdoff,
    output reg        pulse,
    output wire       busy,
    output reg  [7:0] count,
    output reg  [7:0] ignored
);
    localparam IDLE = 2'd0, WAIT = 2'd1, HIGH = 2'd2, HOLD = 2'd3;
    reg [1:0] st;
    reg [3:0] cnt, d_q, w_q, h_q;
    assign busy = (st != IDLE);
    always @(posedge clk) begin
        if (rst) begin
            st <= IDLE; cnt <= 4'd0; pulse <= 1'b0; count <= 8'd0; ignored <= 8'd0;
            d_q <= 4'd0; w_q <= 4'd0; h_q <= 4'd0;
        end else begin
            if (trig && st != IDLE && ignored != 8'hFF)
                ignored <= ignored + 8'd1;
            case (st)
                IDLE: if (trig && width != 4'd0) begin
                          d_q <= delay; w_q <= width; h_q <= holdoff;
                          if (delay == 4'd0) begin
                              st <= HIGH; pulse <= 1'b1; cnt <= 4'd1; count <= count + 8'd1;
                          end else begin
                              st <= WAIT; cnt <= 4'd1;
                          end
                      end
                WAIT: if (cnt == d_q) begin
                          st <= HIGH; pulse <= 1'b1; cnt <= 4'd1; count <= count + 8'd1;
                      end else
                          cnt <= cnt + 4'd1;
                HIGH: if (cnt == w_q) begin
                          pulse <= 1'b0; cnt <= 4'd1;
                          st <= (h_q == 4'd0) ? IDLE : HOLD;
                      end else
                          cnt <= cnt + 4'd1;
                HOLD: if (cnt == h_q)
                          st <= IDLE;
                      else
                          cnt <= cnt + 4'd1;
            endcase
        end
    end
endmodule
