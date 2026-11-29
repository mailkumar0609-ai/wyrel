    integer i, k;
    task kick_seq; begin in_wr = 1; in_wdata = 8'hA5; tick; in_wdata = 8'h5A; tick; in_wr = 0; end endtask
    initial begin
        in_rst = 1; tick; tick; in_rst = 0;
        in_enable = 1; in_timeout = 12'd40;
        repeat (30) tick; kick_seq; repeat (30) tick; kick_seq;   // kicked in time
        in_wr = 1; in_wdata = 8'hA5; tick; in_wdata = 8'h00; tick; in_wdata = 8'h5A; tick; in_wr = 0;  // broken kick
        in_wr = 1; in_wdata = 8'h5A; tick; in_wr = 0;                // 5A without A5
        repeat (60) tick;                                            // bite
        kick_seq; repeat (5) tick;                                   // no recovery once bitten
        in_enable = 0; tick; in_enable = 1;                          // disable clears count (bite stays)
        in_rst = 1; tick; in_rst = 0;
        in_timeout = 12'd4095; repeat (2100) tick; kick_seq; repeat (4200) tick;   // full-width timeout
        for (i = 0; i < 300; i = i + 1) begin
            in_rst = 1; tick; in_rst = 0;
            in_timeout = (i % 3 == 0) ? ($random & 12'h0FF) : ($random & 12'h03F);
            for (k = 0; k < 120; k = k + 1) begin
                case ($random & 15)
                    0: kick_seq;
                    1: begin in_wr = 1; in_wdata = 8'hA5; tick; in_wr = 0; end
                    2: begin in_wr = 1; in_wdata = $random; tick; in_wr = 0; end
                    3: begin in_enable = 0; tick; in_enable = 1; end
                    default: tick;
                endcase
            end
        end
        finish_test;
    end
