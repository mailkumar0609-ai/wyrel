// Timer with prescaler, compare match and sticky interrupt flag
module timer (
    input  wire       clk,
    input  wire       rst,
    input  wire       en,
    input  wire       clr_irq,
    input  wire [3:0] prescale,
    input  wire [7:0] compare,
    output reg  [7:0] count,
    output reg        irq
);
    reg [3:0] pcnt;
    always @(posedge clk) begin
        if (rst) begin
            pcnt <= 4'd0; count <= 8'd0; irq <= 1'b0;
        end else begin
            if (clr_irq)
                irq <= 1'b0;
            if (en) begin
                if (pcnt == prescale) begin
                    pcnt <= 4'd0;
                    if (count == compare) begin
                        count <= 8'd0;
                        irq <= 1'b1;
                    end else
                        count <= count + 8'd1;
                end else
                    pcnt <= pcnt + 4'd1;
            end
        end
    end
endmodule
