// 8-input priority encoder (highest index wins)
module priority_enc (
    input  wire [7:0] req,
    output reg  [2:0] idx,
    output wire       valid
);
    integer k;
    assign valid = |req;
    always @(*) begin
        idx = 3'd0;
        for (k = 0; k < 8; k = k + 1)
            if (req[k])
                idx = k;
    end
endmodule
