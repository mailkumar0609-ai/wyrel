// 4-requester round-robin arbiter (registered one-hot grant)
module rr_arbiter (
    input  wire       clk,
    input  wire       rst,
    input  wire [3:0] req,
    output reg  [3:0] grant
);
    reg [1:0] last;
    reg [1:0] idx;
    reg       found;
    integer   k;
    always @(posedge clk) begin
        if (rst) begin
            grant <= 4'd0;
            last  <= 2'd3;
        end else begin
            found = 1'b0;
            grant <= 4'd0;
            for (k = 1; k <= 4; k = k + 1) begin
                idx = last + k;
                if (!found && req[idx]) begin
                    found = 1'b1;
                    grant <= (4'd1 << idx);
                    last  <= idx;
                end
            end
        end
    end
endmodule
