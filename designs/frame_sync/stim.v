    integer i, f, j, gap;
    task frame(input integer g); begin            // sync pulse after g idle cycles
        in_sync = 0; repeat (g) tick; in_sync = 1; tick; in_sync = 0;
    end endtask
    initial begin
        in_rst = 1; tick; tick; in_rst = 0;
        in_period = 6'd10;
        frame(3);                                             // first sync: early -> restarts timing
        for (f = 0; f < 5; f = f + 1) frame(9);              // exact period -> lock on 3rd
        frame(8); frame(10); frame(9);                         // -1 / +1 edges of window
        frame(7);                                             // too early: ignored while locked
        in_sync = 0; repeat (12) tick;                        // one miss (flywheel)
        frame(9); in_sync = 0; repeat (30) tick;              // two misses -> unlock
        for (f = 0; f < 4; f = f + 1) frame(10);             // relock at +1 jitter
        in_period = 6'd4;  for (f = 0; f < 6; f = f + 1) frame(3);
        in_period = 6'd63; for (f = 0; f < 6; f = f + 1) frame(63);
        in_rst = 1; tick; in_rst = 0;
        for (i = 0; i < 120; i = i + 1) begin
            in_period = 6'd8 + ($random & 7);
            gap = in_period - 1 + (($random % 4 == 0) ? (($random % 5) - 2) : 0);
            if ($random % 10 == 0) begin in_sync = 0; repeat (in_period + 3) tick; end
            else frame(gap < 0 ? 0 : gap);
        end
        finish_test;
    end
