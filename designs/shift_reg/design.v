// 8-bit bidirectional shift register with parallel load
module shift_reg (
    input  wire       clk,
    input  wire       rst,
    input  wire       load,
    input  wire       en,
    input  wire       dir,
    input  wire       sin,
    input  wire [7:0] d,
    output reg  [7:0] q
);
    always @(posedge clk) begin
        if (rst)
            q <= 8'd0;
        else if (load)
            q <= d;
        else if (en) begin
            if (dir)
                q <= {q[6:0], sin};
            else
                q <= {sin, q[7:1]};
        end
    end
endmodule
