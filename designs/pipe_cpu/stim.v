    reg [7:0] rom [0:15]; integer i, p;
    always @(*) in_imem_data = rom[d_imem_addr];
    task load_prog(input integer which); begin
        for (i = 0; i < 16; i = i + 1) rom[i] = $random;
        case (which)
            0: begin  // countdown loop: r0 = 5; r1 = 1; loop: r2 = r2 + r0 (accumulate); r0 = r0 - r1; bnz r0 loop
                rom[0] = {2'd0, 2'd0, 4'd5}; rom[1] = {2'd0, 2'd1, 4'd1}; rom[2] = {2'd0, 2'd2, 4'd0};
                rom[3] = {2'd1, 2'd2, 2'd0, 2'd0}; rom[4] = {2'd2, 2'd0, 2'd1, 2'd0}; rom[5] = {2'd3, 2'd0, 4'd3};
                rom[6] = {2'd0, 2'd3, 4'd15}; rom[7] = {2'd1, 2'd3, 2'd3, 2'd0}; rom[8] = {2'd3, 2'd3, 4'd8};
            end
            1: begin  // back-to-back dependencies exercise forwarding on both operands
                rom[0] = {2'd0, 2'd0, 4'd9}; rom[1] = {2'd1, 2'd0, 2'd0, 2'd0}; rom[2] = {2'd1, 2'd1, 2'd0, 2'd0};
                rom[3] = {2'd2, 2'd1, 2'd1, 2'd0}; rom[4] = {2'd1, 2'd2, 2'd1, 2'd0}; rom[5] = {2'd2, 2'd0, 2'd2, 2'd0};
                rom[6] = {2'd3, 2'd1, 4'd6};       // r1 == 0 -> falls through
                rom[7] = {2'd3, 2'd0, 4'd0};       // r0 != 0 -> jumps back to 0
            end
            default: ;  // fully random program
        endcase
    end endtask
    initial begin
        for (p = 0; p < 40; p = p + 1) begin
            load_prog(p < 2 ? p : 2);
            in_rst = 1; tick; tick; in_rst = 0;
            repeat (p < 2 ? 120 : 60) tick;
        end
        finish_test;
    end
