// Token-bucket rate limiter with saturating drop counter
module token_bucket (
    input  wire       clk,
    input  wire       rst,
    input  wire [3:0] period,
    input  wire [3:0] burst,
    input  wire       req,
    output wire       grant,
    output reg  [3:0] tokens,
    output reg  [7:0] dropped
);
    reg  [3:0] tick_cnt;
    reg  [4:0] nxt;
    wire       refill = (tick_cnt == period);
    assign grant = req && (tokens != 4'd0);
    always @(*) begin
        nxt = {1'b0, tokens} - (grant ? 5'd1 : 5'd0) + (refill ? 5'd1 : 5'd0);
        if (nxt > {1'b0, burst})
            nxt = {1'b0, burst};
    end
    always @(posedge clk) begin
        if (rst) begin
            tick_cnt <= 4'd0; tokens <= 4'd0; dropped <= 8'd0;
        end else begin
            tick_cnt <= refill ? 4'd0 : tick_cnt + 4'd1;
            tokens   <= nxt[3:0];
            if (req && !grant && dropped != 8'hFF)
                dropped <= dropped + 8'd1;
        end
    end
endmodule
