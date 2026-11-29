    integer i, a, b, c;
    task fire(input [3:0] d, input [3:0] w, input [3:0] h); begin
        in_delay = d; in_width = w; in_holdoff = h; in_trig = 1; tick; in_trig = 0;
        in_delay = $random; in_width = $random; in_holdoff = $random;     // latched values must be used
    end endtask
    initial begin
        in_rst = 1; tick; tick; in_rst = 0;
        fire(0, 1, 0); fire(0, 1, 0); repeat (3) tick;                          // back-to-back minimum
        fire(1, 1, 1); repeat (6) tick;
        fire(0, 0, 5); repeat (3) tick;                                         // width 0: nothing
        for (a = 0; a < 16; a = a + 5) for (b = 1; b < 16; b = b + 7) for (c = 0; c < 16; c = c + 5) begin
            fire(a, b, c);
            while (d_busy) begin in_trig = ($random % 4 == 0); tick; end
            in_trig = 0; tick;
        end
        in_trig = 1; in_delay = 15; in_width = 15; in_holdoff = 15; repeat (400) tick;   // saturate ignored
        in_trig = 0; in_rst = 1; tick; in_rst = 0;
        for (i = 0; i < 500; i = i + 1) begin
            in_trig = ($random % 5 == 0); in_delay = $random % 4; in_width = $random % 5; in_holdoff = $random % 4;
            tick;
        end
        finish_test;
    end
