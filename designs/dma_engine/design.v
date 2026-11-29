// DMA engine: register block + transfer FSM + 64-byte memory
module dma_engine (
    input  wire       clk,
    input  wire       rst,
    input  wire       wr_en,
    input  wire [7:0] addr,
    input  wire [7:0] wdata,
    output wire [7:0] rdata,
    output wire       irq,
    output wire       busy,
    input  wire [5:0] dbg_addr,
    output wire [7:0] dbg_data
);
    wire [5:0] src, dst, len, raddr, waddr;
    wire [7:0] mem_rdata, mem_wdata;
    wire       start, done_pulse, err_pulse, we;
    dma_regs u_regs (.clk(clk), .rst(rst), .wr_en(wr_en), .addr(addr), .wdata(wdata), .rdata(rdata),
                     .busy(busy), .done_pulse(done_pulse), .err_pulse(err_pulse),
                     .src(src), .dst(dst), .len(len), .start(start), .irq(irq));
    dma_xfer u_xfer (.clk(clk), .rst(rst), .start(start), .src(src), .dst(dst), .len(len),
                     .busy(busy), .done_pulse(done_pulse), .err_pulse(err_pulse),
                     .raddr(raddr), .rdata(mem_rdata), .we(we), .waddr(waddr), .wdata(mem_wdata));
    dma_mem  u_mem  (.clk(clk), .we(we), .waddr(waddr), .wdata(mem_wdata), .raddr(raddr),
                     .rdata(mem_rdata), .dbg_addr(dbg_addr), .dbg_data(dbg_data));
endmodule

// Registers: 0x00 SRC, 0x01 DST, 0x02 LEN (6-bit, ignored while busy)
//            0x03 CTRL  write: bit0 = start, bit1 = irq enable;  read: {6'b0, irq_en, 1'b0}
//            0x04 STATUS read: {5'b0, err, done, busy}; write 1 to bit1 clears done, bit2 clears err
module dma_regs (
    input  wire       clk,
    input  wire       rst,
    input  wire       wr_en,
    input  wire [7:0] addr,
    input  wire [7:0] wdata,
    output reg  [7:0] rdata,
    input  wire       busy,
    input  wire       done_pulse,
    input  wire       err_pulse,
    output reg  [5:0] src,
    output reg  [5:0] dst,
    output reg  [5:0] len,
    output wire       start,
    output wire       irq
);
    reg done, err, irq_en;
    assign start = wr_en && (addr == 8'h03) && wdata[0];
    assign irq   = irq_en && (done || err);
    always @(*) begin
        case (addr)
            8'h00:   rdata = {2'b00, src};
            8'h01:   rdata = {2'b00, dst};
            8'h02:   rdata = {2'b00, len};
            8'h03:   rdata = {6'd0, irq_en, 1'b0};
            8'h04:   rdata = {5'd0, err, done, busy};
            default: rdata = 8'h00;
        endcase
    end
    always @(posedge clk) begin
        if (rst) begin
            src <= 6'd0; dst <= 6'd0; len <= 6'd0; done <= 1'b0; err <= 1'b0; irq_en <= 1'b0;
        end else begin
            if (wr_en && !busy) begin
                if (addr == 8'h00) src <= wdata[5:0];
                if (addr == 8'h01) dst <= wdata[5:0];
                if (addr == 8'h02) len <= wdata[5:0];
            end
            if (wr_en && addr == 8'h03) irq_en <= wdata[1];
            if (done_pulse)                           done <= 1'b1;
            else if (wr_en && addr == 8'h04 && wdata[1]) done <= 1'b0;
            if (err_pulse)                            err <= 1'b1;
            else if (wr_en && addr == 8'h04 && wdata[2]) err <= 1'b0;
        end
    end
endmodule

// Transfer FSM: 2 cycles per byte (read, then write), increasing addresses
module dma_xfer (
    input  wire       clk,
    input  wire       rst,
    input  wire       start,
    input  wire [5:0] src,
    input  wire [5:0] dst,
    input  wire [5:0] len,
    output reg        busy,
    output reg        done_pulse,
    output reg        err_pulse,
    output wire [5:0] raddr,
    input  wire [7:0] rdata,
    output wire       we,
    output wire [5:0] waddr,
    output wire [7:0] wdata
);
    reg [5:0] i, s_q, d_q, l_q;
    reg       phase;
    reg [7:0] buf_q;
    assign raddr = s_q + i;
    assign we    = busy && phase;
    assign waddr = d_q + i;
    assign wdata = buf_q;
    always @(posedge clk) begin
        if (rst) begin
            busy <= 1'b0; done_pulse <= 1'b0; err_pulse <= 1'b0; i <= 6'd0; phase <= 1'b0;
            s_q <= 6'd0; d_q <= 6'd0; l_q <= 6'd0; buf_q <= 8'd0;
        end else begin
            done_pulse <= 1'b0;
            err_pulse  <= 1'b0;
            if (!busy) begin
                if (start) begin
                    if (len == 6'd0 || len > 6'd32 || ({1'b0, src} + len > 7'd64) || ({1'b0, dst} + len > 7'd64))
                        err_pulse <= 1'b1;
                    else begin
                        busy <= 1'b1; s_q <= src; d_q <= dst; l_q <= len; i <= 6'd0; phase <= 1'b0;
                    end
                end
            end else if (!phase) begin
                buf_q <= rdata;
                phase <= 1'b1;
            end else begin
                phase <= 1'b0;
                if (i == l_q - 6'd1) begin
                    busy <= 1'b0; done_pulse <= 1'b1;
                end else
                    i <= i + 6'd1;
            end
        end
    end
endmodule

// 64 x 8 memory, initial contents mem[k] = (k * 7 + 3) mod 256; async read, sync write
module dma_mem (
    input  wire       clk,
    input  wire       we,
    input  wire [5:0] waddr,
    input  wire [7:0] wdata,
    input  wire [5:0] raddr,
    output wire [7:0] rdata,
    input  wire [5:0] dbg_addr,
    output wire [7:0] dbg_data
);
    reg [7:0] m [0:63];
    integer k;
    initial for (k = 0; k < 64; k = k + 1) m[k] = k * 7 + 3;
    always @(posedge clk) if (we) m[waddr] <= wdata;
    assign rdata    = m[raddr];
    assign dbg_data = m[dbg_addr];
endmodule
