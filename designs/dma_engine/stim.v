    integer i, n;
    task wr(input [7:0] a, input [7:0] v); begin in_wr_en = 1; in_addr = a; in_wdata = v; tick; in_wr_en = 0; end endtask
    task run(input [5:0] s, input [5:0] d, input [5:0] l, input ie); begin
        wr(8'h00, s); wr(8'h01, d); wr(8'h02, l); wr(8'h03, {6'd0, ie, 1'b1});
        in_addr = 8'h04;
        for (n = 0; n < 80 && d_busy; n = n + 1) begin in_dbg_addr = $random; tick; end
        tick;
        for (n = 0; n < 64; n = n + 1) begin in_dbg_addr = n; in_addr = (n % 5 == 0) ? 8'h04 : n % 4; tick; end
    end endtask
    initial begin
        in_rst = 1; tick; tick; in_rst = 0;
        for (n = 0; n < 6; n = n + 1) begin in_addr = n; tick; end              // reset values
        run(6'd0, 6'd32, 6'd1, 1);  wr(8'h04, 8'h02);                         // single byte, irq, clear done
        run(6'd0, 6'd32, 6'd32, 0);                                            // max length
        run(6'd10, 6'd12, 6'd8, 1);                                            // overlapping, forward copy
        run(6'd40, 6'd0, 6'd24, 0);                                            // ends exactly at 64
        run(6'd41, 6'd0, 6'd24, 1);                                            // src overflow -> err
        wr(8'h04, 8'h04);
        run(6'd0, 6'd41, 6'd23, 1); run(6'd5, 6'd6, 6'd0, 0); run(6'd5, 6'd6, 6'd33, 0);  // dst overflow, len 0, len 33
        wr(8'h04, 8'h06);
        wr(8'h00, 6'd1); wr(8'h01, 6'd50); wr(8'h02, 6'd10); wr(8'h03, 8'h03);  // config writes while busy are ignored
        wr(8'h00, 6'd20); wr(8'h02, 6'd2); wr(8'h03, 8'h01);
        while (d_busy) tick;
        for (i = 0; i < 120; i = i + 1) begin
            if ($random % 3 == 0) run($random, $random, $random % 12, $random);
            else run($random & 31, ($random & 31) + 16, ($random & 15) + 1, $random);
            if ($random % 4 == 0) wr(8'h04, $random);
            if (i == 80) begin in_rst = 1; tick; in_rst = 0; end
        end
        finish_test;
    end
