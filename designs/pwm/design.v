// 4-bit PWM generator
module pwm (
    input  wire       clk,
    input  wire       rst,
    input  wire [3:0] duty,
    output wire       out
);
    reg [3:0] cnt;
    always @(posedge clk) begin
        if (rst)
            cnt <= 4'd0;
        else
            cnt <= cnt + 4'd1;
    end
    assign out = (cnt < duty);
endmodule
