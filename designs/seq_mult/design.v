// 8x8 sequential shift-and-add multiplier (8 cycles)
module seq_mult (
    input  wire        clk,
    input  wire        rst,
    input  wire        start,
    input  wire [7:0]  a,
    input  wire [7:0]  b,
    output reg  [15:0] p,
    output reg         done,
    output wire        busy
);
    reg [15:0] mcand;
    reg [7:0]  mplier;
    reg [3:0]  n;
    reg        active;
    assign busy = active;
    always @(posedge clk) begin
        if (rst) begin
            active <= 1'b0; done <= 1'b0; p <= 16'd0; n <= 4'd0; mcand <= 16'd0; mplier <= 8'd0;
        end else begin
            done <= 1'b0;
            if (!active) begin
                if (start) begin
                    active <= 1'b1; p <= 16'd0; mcand <= {8'd0, a}; mplier <= b; n <= 4'd0;
                end
            end else begin
                if (mplier[0])
                    p <= p + mcand;
                mcand  <= mcand << 1;
                mplier <= mplier >> 1;
                n      <= n + 4'd1;
                if (n == 4'd7) begin
                    active <= 1'b0;
                    done   <= 1'b1;
                end
            end
        end
    end
endmodule
