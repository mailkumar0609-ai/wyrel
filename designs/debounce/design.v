// Debouncer: output follows input after it differs for 4 consecutive cycles
module debounce (
    input  wire clk,
    input  wire rst,
    input  wire noisy,
    output reg  clean
);
    reg [2:0] cnt;
    always @(posedge clk) begin
        if (rst) begin
            clean <= 1'b0; cnt <= 3'd0;
        end else if (noisy == clean)
            cnt <= 3'd0;
        else if (cnt == 3'd3) begin
            clean <= noisy; cnt <= 3'd0;
        end else
            cnt <= cnt + 3'd1;
    end
endmodule
