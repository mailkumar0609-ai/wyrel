// 4-deep, 8-bit synchronous FIFO
module fifo (
    input  wire       clk,
    input  wire       rst,
    input  wire       wr_en,
    input  wire       rd_en,
    input  wire [7:0] din,
    output reg  [7:0] dout,
    output wire       full,
    output wire       empty
);
    reg [7:0] mem [0:3];
    reg [1:0] wr_ptr, rd_ptr;
    reg [2:0] cnt;
    assign full  = (cnt == 3'd4);
    assign empty = (cnt == 3'd0);
    always @(posedge clk) begin
        if (rst) begin
            wr_ptr <= 2'd0; rd_ptr <= 2'd0; cnt <= 3'd0; dout <= 8'd0;
        end else begin
            if (wr_en && !full) begin
                mem[wr_ptr] <= din;
                wr_ptr <= wr_ptr + 2'd1;
            end
            if (rd_en && !empty) begin
                dout <= mem[rd_ptr];
                rd_ptr <= rd_ptr + 2'd1;
            end
            if ((wr_en && !full) && !(rd_en && !empty))
                cnt <= cnt + 3'd1;
            else if (!(wr_en && !full) && (rd_en && !empty))
                cnt <= cnt - 3'd1;
        end
    end
endmodule
