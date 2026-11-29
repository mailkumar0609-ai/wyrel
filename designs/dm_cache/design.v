// Direct-mapped write-through cache: 4 lines, 8-bit addresses (tag = addr[7:2], index = addr[1:0])
// Backing memory initialised to addr ^ 0x5A. Read miss takes 3 cycles. No write-allocate.
module dm_cache (
    input  wire        clk,
    input  wire        rst,
    input  wire        req,
    input  wire        we,
    input  wire [7:0]  addr,
    input  wire [7:0]  wdata,
    output reg  [7:0]  rdata,
    output reg         hit,
    output reg         ready,
    output wire        busy,
    output reg  [15:0] hits,
    output reg  [15:0] misses
);
    reg [7:0] mem    [0:255];
    reg [7:0] data_q [0:3];
    reg [5:0] tag_q  [0:3];
    reg [3:0] valid_q;
    reg [1:0] wait_cnt;
    reg [7:0] addr_q;
    reg       busy_q;
    integer   k;
    initial for (k = 0; k < 256; k = k + 1) mem[k] = k ^ 8'h5A;
    wire [1:0] idx = addr[1:0];
    wire [5:0] tag = addr[7:2];
    wire       line_hit = valid_q[idx] && (tag_q[idx] == tag);
    assign busy = busy_q;
    always @(posedge clk) begin
        if (rst) begin
            valid_q <= 4'd0; busy_q <= 1'b0; ready <= 1'b0; hit <= 1'b0; rdata <= 8'd0;
            hits <= 16'd0; misses <= 16'd0; wait_cnt <= 2'd0; addr_q <= 8'd0;
        end else begin
            ready <= 1'b0;
            hit   <= 1'b0;
            if (busy_q) begin
                if (wait_cnt == 2'd2) begin
                    busy_q <= 1'b0; ready <= 1'b1; rdata <= mem[addr_q];
                    data_q[addr_q[1:0]]  <= mem[addr_q];
                    tag_q[addr_q[1:0]]   <= addr_q[7:2];
                    valid_q[addr_q[1:0]] <= 1'b1;
                end else
                    wait_cnt <= wait_cnt + 2'd1;
            end else if (req) begin
                if (we) begin
                    mem[addr] <= wdata;
                    if (line_hit) data_q[idx] <= wdata;
                    ready <= 1'b1;
                end else if (line_hit) begin
                    rdata <= data_q[idx]; hit <= 1'b1; ready <= 1'b1; hits <= hits + 16'd1;
                end else begin
                    busy_q <= 1'b1; addr_q <= addr; wait_cnt <= 2'd0; misses <= misses + 16'd1;
                end
            end
        end
    end
endmodule
