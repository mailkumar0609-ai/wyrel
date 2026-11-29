// 3-stage pipelined CPU (fetch -> execute -> writeback) with forwarding and branch squash
// instr = {op[1:0], rd[1:0], imm4 | {rs[1:0], 2'b00}}
//   op 0: LI  rd, imm4   rd = imm4
//   op 1: ADD rd, rs     rd = rd + rs
//   op 2: SUB rd, rs     rd = rd - rs
//   op 3: BNZ rd, imm4   if (rd != 0) pc = imm4  (the instruction already fetched is squashed)
module pipe_cpu (
    input  wire       clk,
    input  wire       rst,
    input  wire [7:0] imem_data,
    output wire [3:0] imem_addr,
    output wire [7:0] r0,
    output wire [7:0] r1,
    output wire [7:0] r2,
    output wire [7:0] r3,
    output reg  [7:0] retired
);
    wire [7:0] instr_q;
    wire       valid_q, redirect, wb_en;
    wire [3:0] target;
    wire [1:0] wb_rd, ra_sel, rb_sel;
    wire [7:0] wb_val, ra_val, rb_val;
    pipe_fetch u_fetch (.clk(clk), .rst(rst), .imem_data(imem_data), .imem_addr(imem_addr),
                        .redirect(redirect), .target(target), .instr_q(instr_q), .valid_q(valid_q));
    pipe_exec  u_exec  (.clk(clk), .rst(rst), .instr(instr_q), .valid(valid_q),
                        .ra_sel(ra_sel), .rb_sel(rb_sel), .ra_val(ra_val), .rb_val(rb_val),
                        .redirect(redirect), .target(target), .wb_en(wb_en), .wb_rd(wb_rd), .wb_val(wb_val));
    pipe_rf    u_rf    (.clk(clk), .rst(rst), .we(wb_en), .wsel(wb_rd), .wval(wb_val),
                        .ra_sel(ra_sel), .rb_sel(rb_sel), .ra_val(ra_val), .rb_val(rb_val),
                        .r0(r0), .r1(r1), .r2(r2), .r3(r3));
    always @(posedge clk) begin
        if (rst) retired <= 8'd0;
        else if (valid_q) retired <= retired + 8'd1;
    end
endmodule

module pipe_fetch (
    input  wire       clk,
    input  wire       rst,
    input  wire [7:0] imem_data,
    output wire [3:0] imem_addr,
    input  wire       redirect,
    input  wire [3:0] target,
    output reg  [7:0] instr_q,
    output reg        valid_q
);
    reg [3:0] pc;
    assign imem_addr = pc;
    always @(posedge clk) begin
        if (rst) begin
            pc <= 4'd0; instr_q <= 8'd0; valid_q <= 1'b0;
        end else begin
            instr_q <= imem_data;
            if (redirect) begin
                pc <= target; valid_q <= 1'b0;
            end else begin
                pc <= pc + 4'd1; valid_q <= 1'b1;
            end
        end
    end
endmodule

module pipe_exec (
    input  wire       clk,
    input  wire       rst,
    input  wire [7:0] instr,
    input  wire       valid,
    output wire [1:0] ra_sel,
    output wire [1:0] rb_sel,
    input  wire [7:0] ra_val,
    input  wire [7:0] rb_val,
    output wire       redirect,
    output wire [3:0] target,
    output reg        wb_en,
    output reg  [1:0] wb_rd,
    output reg  [7:0] wb_val
);
    wire [1:0] op = instr[7:6];
    assign ra_sel = instr[5:4];
    assign rb_sel = instr[3:2];
    // forwarding: the writeback-stage result is newer than the register file
    wire [7:0] a = (wb_en && wb_rd == ra_sel) ? wb_val : ra_val;
    wire [7:0] b = (wb_en && wb_rd == rb_sel) ? wb_val : rb_val;
    assign redirect = valid && (op == 2'd3) && (a != 8'd0);
    assign target   = instr[3:0];
    always @(posedge clk) begin
        if (rst) begin
            wb_en <= 1'b0; wb_rd <= 2'd0; wb_val <= 8'd0;
        end else begin
            wb_en <= valid && (op != 2'd3);
            wb_rd <= ra_sel;
            case (op)
                2'd0:    wb_val <= {4'd0, instr[3:0]};
                2'd1:    wb_val <= a + b;
                2'd2:    wb_val <= a - b;
                default: wb_val <= 8'd0;
            endcase
        end
    end
endmodule

module pipe_rf (
    input  wire       clk,
    input  wire       rst,
    input  wire       we,
    input  wire [1:0] wsel,
    input  wire [7:0] wval,
    input  wire [1:0] ra_sel,
    input  wire [1:0] rb_sel,
    output wire [7:0] ra_val,
    output wire [7:0] rb_val,
    output wire [7:0] r0,
    output wire [7:0] r1,
    output wire [7:0] r2,
    output wire [7:0] r3
);
    reg [7:0] r [0:3];
    assign ra_val = r[ra_sel];
    assign rb_val = r[rb_sel];
    assign r0 = r[0];
    assign r1 = r[1];
    assign r2 = r[2];
    assign r3 = r[3];
    always @(posedge clk) begin
        if (rst) begin
            r[0] <= 8'd0; r[1] <= 8'd0; r[2] <= 8'd0; r[3] <= 8'd0;
        end else if (we)
            r[wsel] <= wval;
    end
endmodule
