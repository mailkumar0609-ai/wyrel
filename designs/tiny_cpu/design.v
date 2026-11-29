// Tiny accumulator CPU: 8-bit instr = {opcode[2:0], imm[4:0]}
module tiny_cpu (
    input  wire       clk,
    input  wire       rst,
    input  wire [7:0] instr,
    output reg  [4:0] pc,
    output reg  [7:0] acc,
    output reg        halted
);
    wire [2:0] opc = instr[7:5];
    wire [4:0] imm = instr[4:0];
    reg  [7:0] r;
    always @(posedge clk) begin
        if (rst) begin
            pc <= 5'd0; acc <= 8'd0; r <= 8'd0; halted <= 1'b0;
        end else if (!halted) begin
            pc <= pc + 5'd1;
            case (opc)
                3'd0: acc <= {3'd0, imm};             // LDI  imm
                3'd1: acc <= acc + {3'd0, imm};       // ADDI imm
                3'd2: acc <= acc - {3'd0, imm};       // SUBI imm
                3'd3: r <= acc;                        // STR
                3'd4: acc <= acc + r;                  // ADDR
                3'd5: if (acc != 8'd0) pc <= imm;      // JNZ  imm
                3'd6: acc <= acc << 1;                 // SHL
                3'd7: halted <= 1'b1;                  // HALT
            endcase
        end
    end
endmodule
