// Watchdog timer: kick by writing 0xA5 then 0x5A; bark at half timeout, bite at timeout
module watchdog (
    input  wire        clk,
    input  wire        rst,
    input  wire        enable,
    input  wire        wr,
    input  wire [7:0]  wdata,
    input  wire [11:0] timeout,
    output reg         bark,
    output reg         bite,
    output reg  [11:0] count
);
    reg armed;
    wire kick = wr && armed && (wdata == 8'h5A);
    always @(posedge clk) begin
        if (rst) begin
            bark <= 1'b0; bite <= 1'b0; count <= 12'd0; armed <= 1'b0;
        end else if (!enable) begin
            count <= 12'd0; bark <= 1'b0; armed <= 1'b0;
        end else if (!bite) begin
            if (wr && wdata == 8'hA5) armed <= 1'b1;
            else if (wr)              armed <= 1'b0;
            if (kick) begin
                count <= 12'd0; bark <= 1'b0;
            end else begin
                if (count == timeout) bite <= 1'b1;
                else count <= count + 12'd1;
                if (count == (timeout >> 1)) bark <= 1'b1;
            end
        end
    end
endmodule
