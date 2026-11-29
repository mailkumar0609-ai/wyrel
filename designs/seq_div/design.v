// 8-bit sequential restoring divider (8 cycles)
module seq_div (
    input  wire       clk,
    input  wire       rst,
    input  wire       start,
    input  wire [7:0] dividend,
    input  wire [7:0] divisor,
    output reg  [7:0] quotient,
    output reg  [7:0] remainder,
    output reg        done
);
    reg [7:0] q, d;
    reg [8:0] r, t, nr;
    reg [7:0] nq;
    reg [3:0] n;
    reg       active;
    always @(posedge clk) begin
        if (rst) begin
            active <= 1'b0; done <= 1'b0; quotient <= 8'd0; remainder <= 8'd0;
            q <= 8'd0; d <= 8'd0; r <= 9'd0; n <= 4'd0;
        end else begin
            done <= 1'b0;
            if (!active) begin
                if (start) begin
                    active <= 1'b1; q <= dividend; d <= divisor; r <= 9'd0; n <= 4'd0;
                end
            end else begin
                t = {r[7:0], q[7]} - {1'b0, d};
                if (t[8]) begin
                    nr = {r[7:0], q[7]};
                    nq = {q[6:0], 1'b0};
                end else begin
                    nr = t;
                    nq = {q[6:0], 1'b1};
                end
                r <= nr;
                q <= nq;
                n <= n + 4'd1;
                if (n == 4'd7) begin
                    active    <= 1'b0;
                    done      <= 1'b1;
                    quotient  <= nq;
                    remainder <= nr[7:0];
                end
            end
        end
    end
endmodule
