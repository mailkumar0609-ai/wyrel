`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1; reg [7:0] rom [0:31]; wire [7:0] instr = rom[pc];
    wire [4:0] pc; wire [7:0] acc; wire halted;
    reg [4:0] mpc, npc; reg [7:0] macc, nacc, mr, nr; reg mh, nh; reg [7:0] ins;
    integer errors = 0, i, prog;
    tiny_cpu dut(.clk(clk), .rst(rst), .instr(instr), .pc(pc), .acc(acc), .halted(halted));
    always #5 clk = ~clk;
    initial begin
        for (prog = 0; prog < 3; prog = prog + 1) begin
            for (i = 0; i < 32; i = i + 1) rom[i] = $random;
            if (prog == 0) begin
                rom[0] = {3'd0, 5'd6};  rom[1] = {3'd2, 5'd2};  rom[2] = {3'd5, 5'd1};
                rom[3] = {3'd0, 5'd7};  rom[4] = {3'd3, 5'd0};  rom[5] = {3'd4, 5'd0};
                rom[6] = {3'd6, 5'd0};  rom[7] = {3'd1, 5'd3};  rom[8] = {3'd2, 5'd31};
                rom[9] = {3'd5, 5'd0};  rom[10] = {3'd7, 5'd0};
            end else
                for (i = 0; i < 32; i = i + 1) if (rom[i][7:5] == 3'd7) rom[i][7:5] = 3'd1;
            rst = 1; @(negedge clk); @(negedge clk); rst = 0;
            mpc = 0; macc = 0; mr = 0; mh = 0;
            for (i = 0; i < 80; i = i + 1) begin
                ins = rom[mpc]; npc = mpc; nacc = macc; nr = mr; nh = mh;
                if (!mh) begin
                    npc = mpc + 1;
                    case (ins[7:5])
                        0: nacc = {3'd0, ins[4:0]};
                        1: nacc = macc + ins[4:0];
                        2: nacc = macc - ins[4:0];
                        3: nr = macc;
                        4: nacc = macc + mr;
                        5: if (macc != 0) npc = ins[4:0];
                        6: nacc = macc << 1;
                        7: nh = 1;
                    endcase
                end
                @(posedge clk); #1;
                mpc = npc; macc = nacc; mr = nr; mh = nh;
                if (pc !== mpc || acc !== macc || halted !== mh) errors = errors + 1;
                @(negedge clk);
            end
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
