    integer i; reg [7:0] regs [0:3];
    initial begin
        regs[0] = 8'h10; regs[1] = 8'h14; regs[2] = 8'h18; regs[3] = 8'h1C;
        in_rst = 1; tick; tick; in_rst = 0;
        for (i = 0; i < 4; i = i + 1) begin in_addr = regs[i]; tick; end           // reset values
        in_wr_en = 1; in_addr = 8'h10; in_wdata = 8'hFF; tick;                      // unmask all
        in_addr = 8'h18; in_wdata = 8'h01; tick; in_wr_en = 0;                      // global enable
        for (i = 0; i < 8; i = i + 1) begin in_irq_in = 8'd1 << i; tick; in_irq_in = 0; tick; end
        in_addr = 8'h14; tick;
        for (i = 0; i < 8; i = i + 1) begin                                          // clear one by one
            in_wr_en = 1; in_wdata = 8'd1 << i; tick; in_wr_en = 0; in_addr = 8'h1C; tick; in_addr = 8'h14;
        end
        for (i = 0; i < 1500; i = i + 1) begin
            in_irq_in = ($random % 3 == 0) ? $random : in_irq_in;
            in_wr_en  = ($random % 4 == 0);
            in_addr   = ($random % 8 == 0) ? $random : regs[$random & 3] + (($random % 16 == 0) ? 1 : 0);
            in_wdata  = $random;
            if (i == 900) in_rst = 1; else in_rst = 0;
            tick;
        end
        finish_test;
    end
