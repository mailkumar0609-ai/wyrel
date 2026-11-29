// Streaming packet parser. Frame: 0x7E | len (1..15) | payload[len] | checksum
// checksum = (len + sum of payload bytes) mod 256
module packet_parser (
    input  wire        clk,
    input  wire        rst,
    input  wire        in_valid,
    input  wire [7:0]  in_byte,
    output reg         pkt_ok,
    output reg         pkt_err,
    output reg  [3:0]  pkt_len,
    output reg  [7:0]  first_byte,
    output reg  [15:0] ok_count,
    output reg  [15:0] err_count
);
    localparam IDLE = 2'd0, LEN = 2'd1, PAY = 2'd2, CHK = 2'd3;
    reg [1:0] state;
    reg [4:0] remaining;
    reg [7:0] sum;
    reg [3:0] len_q;
    always @(posedge clk) begin
        if (rst) begin
            state <= IDLE; remaining <= 5'd0; sum <= 8'd0; len_q <= 4'd0;
            pkt_ok <= 1'b0; pkt_err <= 1'b0; pkt_len <= 4'd0; first_byte <= 8'd0;
            ok_count <= 16'd0; err_count <= 16'd0;
        end else begin
            pkt_ok  <= 1'b0;
            pkt_err <= 1'b0;
            if (in_valid) begin
                case (state)
                    IDLE: if (in_byte == 8'h7E) state <= LEN;
                    LEN: begin
                        if (in_byte == 8'd0 || in_byte > 8'd15) begin
                            pkt_err <= 1'b1; err_count <= err_count + 16'd1; state <= IDLE;
                        end else begin
                            len_q <= in_byte[3:0]; remaining <= in_byte[4:0]; sum <= in_byte; state <= PAY;
                        end
                    end
                    PAY: begin
                        if (remaining == {1'b0, len_q}) first_byte <= in_byte;
                        sum <= sum + in_byte;
                        remaining <= remaining - 5'd1;
                        if (remaining == 5'd1) state <= CHK;
                    end
                    CHK: begin
                        if (in_byte == sum) begin
                            pkt_ok <= 1'b1; pkt_len <= len_q; ok_count <= ok_count + 16'd1;
                        end else begin
                            pkt_err <= 1'b1; err_count <= err_count + 16'd1;
                        end
                        state <= IDLE;
                    end
                endcase
            end
        end
    end
endmodule
