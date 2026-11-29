    integer i, k;
    initial begin
        in_rst = 1; tick; tick; in_rst = 0;
        in_period = 4'd3; in_burst = 4'd4; in_req = 0; repeat (40) tick;       // fill to cap
        in_req = 1; repeat (12) tick; in_req = 0;                              // drain + drops
        in_period = 4'd0; in_burst = 4'd15; repeat (20) tick;                  // refill every cycle, cap 15
        in_req = 1; repeat (5) tick;                                           // grant+refill same cycle
        in_burst = 4'd2; tick; in_req = 0; repeat (3) tick;                    // lowering burst clamps tokens
        in_period = 4'd15; in_burst = 4'd0; in_req = 1; repeat (300) tick;     // burst 0: every req dropped, saturate at 255
        in_req = 0; in_rst = 1; tick; in_rst = 0;
        for (i = 0; i < 60; i = i + 1) begin
            in_period = $random; in_burst = $random;
            for (k = 0; k < 40; k = k + 1) begin
                in_req = ($random % 3 == 0);
                tick;
            end
            if (i == 30) begin in_rst = 1; tick; in_rst = 0; end
        end
        finish_test;
    end
