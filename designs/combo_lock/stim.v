    integer i, t; reg [15:0] cur;
    task enter(input [15:0] c); begin
        for (t = 3; t >= 0; t = t - 1) begin
            in_key_valid = 1; in_key = c[t*4 +: 4]; tick;
            in_key_valid = 0; if ($random % 3 == 0) tick;
        end
    end endtask
    initial begin
        cur = 16'h1234;
        in_rst = 1; tick; tick; in_rst = 0;
        enter(16'h1234); enter(16'h1235);                        // open, then a near miss
        enter(16'h1234);
        in_set_mode = 1; tick; in_set_mode = 0; enter(16'hBEEF); cur = 16'hBEEF;   // change code
        enter(16'h1234); enter(16'hBEEF);                         // old code fails, new opens
        enter(16'h0000); enter(16'hBEEE); enter(16'hFFFF);        // 3 fails -> lockout
        enter(16'hBEEF);                                          // ignored while locked
        repeat (1010) tick;
        enter(16'hBEEF);
        for (i = 0; i < 400; i = i + 1) begin
            case ($random & 3)
                0: enter(cur);
                1: enter(cur ^ (16'd1 << ($random & 15)));
                2: begin in_set_mode = 1; tick; in_set_mode = 0; cur = $random; enter(cur); end
                3: begin in_key_valid = $random; in_key = $random; tick; end
            endcase
            if (d_locked_out) repeat (1005) tick;
            if (i == 200) begin in_rst = 1; tick; in_rst = 0; cur = 16'h1234; end
        end
        finish_test;
    end
