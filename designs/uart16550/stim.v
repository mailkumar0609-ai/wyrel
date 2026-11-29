    // serial loopback: TX pin feeds RX pin (the core also has an internal loopback mode)
    always @(*) in_srx_pad_i = d_stx_pad_o;
    reg [7:0] rd; integer i, n, guard;
    task wb_write(input [2:0] a, input [7:0] v); begin
        in_wb_adr_i = a; in_wb_dat_i = v; in_wb_sel_i = 4'h1; in_wb_we_i = 1; in_wb_stb_i = 1; in_wb_cyc_i = 1;
        tick; while (!d_wb_ack_o) tick;
        in_wb_we_i = 0; in_wb_stb_i = 0; in_wb_cyc_i = 0; tick; tick;
    end endtask
    task wb_read(input [2:0] a); begin
        in_wb_adr_i = a; in_wb_we_i = 0; in_wb_sel_i = 4'h1; in_wb_stb_i = 1; in_wb_cyc_i = 1;
        tick; while (!d_wb_ack_o) tick;
        rd = d_wb_dat_o; in_wb_stb_i = 0; in_wb_cyc_i = 0; tick; tick;
    end endtask
    task drain; begin           // read RBR while LSR.DR (bit0) is set
        guard = 0; wb_read(3'd5);
        while (rd[0] && guard < 40) begin wb_read(3'd0); wb_read(3'd5); guard = guard + 1; end
    end endtask
    task wait_tx_empty; begin   // LSR.TEMT (bit6)
        guard = 0; wb_read(3'd5);
        while (!rd[6] && guard < 3000) begin wb_read(3'd5); guard = guard + 1; end
    end endtask
    task send(input [7:0] c); begin wb_write(3'd0, c); end endtask
    initial begin
        in_cts_pad_i = 1; in_dsr_pad_i = 1; in_ri_pad_i = 1; in_dcd_pad_i = 1;
        in_wb_rst_i = 1; tick; tick; in_wb_rst_i = 0; repeat (3) tick;
        for (i = 0; i < 8; i = i + 1) wb_read(i);                              // reset values
        wb_write(3'd3, 8'h83); wb_write(3'd0, 8'h01); wb_write(3'd1, 8'h00);    // DLAB: divisor = 1
        wb_read(3'd0); wb_read(3'd1);
        wb_write(3'd3, 8'h03);                                                  // 8N1
        wb_write(3'd2, 8'h07);                                                  // FIFOs on + clear, trigger 1
        wb_write(3'd1, 8'h0F);                                                  // all interrupts
        wb_read(3'd2); wb_read(3'd5);
        send(8'h55); send(8'hA5); send(8'h00); send(8'hFF);
        wait_tx_empty; repeat (200) tick; wb_read(3'd2); drain; wb_read(3'd2);
        wb_write(3'd3, 8'h1B); send(8'h3C); send(8'hC3); wait_tx_empty; repeat (200) tick; drain;   // 8E1
        wb_write(3'd3, 8'h0B); send(8'h96); wait_tx_empty; repeat (200) tick; drain;                // 8O1
        wb_write(3'd3, 8'h07); send(8'h81); wait_tx_empty; repeat (200) tick; drain;                // 8N2
        wb_write(3'd3, 8'h00); send(8'h1F); send(8'h0A); wait_tx_empty; repeat (200) tick; drain;   // 5N1
        wb_write(3'd3, 8'h03);
        wb_write(3'd2, 8'hC1);                                                  // trigger level 14
        for (n = 0; n < 20; n = n + 1) send(8'h40 + n);                         // overflow TX + RX FIFOs
        wait_tx_empty; repeat (400) tick; wb_read(3'd5); wb_read(3'd2); drain; wb_read(3'd5);
        send(8'h77); repeat (900) tick; wb_read(3'd2); drain;                   // receiver timeout interrupt
        wb_write(3'd3, 8'h43); repeat (400) tick; wb_read(3'd5); wb_write(3'd3, 8'h03);   // break
        repeat (300) tick; wb_read(3'd5); drain; wb_read(3'd2);
        wb_write(3'd4, 8'h0F);                                                  // modem outputs
        in_cts_pad_i = 0; tick; in_dsr_pad_i = 0; tick; in_ri_pad_i = 0; tick; in_dcd_pad_i = 0; tick;
        wb_read(3'd2); wb_read(3'd6); wb_read(3'd6);
        in_ri_pad_i = 1; tick; wb_read(3'd6);
        wb_write(3'd4, 8'h1F); send(8'h5A); send(8'hA5); repeat (500) tick; drain;   // internal loopback
        wb_read(3'd6); wb_write(3'd4, 8'h00);
        wb_write(3'd7, 8'hC3); wb_read(3'd7);                                   // scratch
        wb_write(3'd2, 8'h06);                                                  // clear FIFOs
        wb_write(3'd3, 8'h83); wb_write(3'd0, 8'h03); wb_write(3'd3, 8'h03);    // divisor 3
        send(8'hE7); wait_tx_empty; repeat (600) tick; drain;
        for (n = 0; n < 6; n = n + 1) begin wb_write(3'd3, {3'b000, $random} & 8'h1F); send($random); wait_tx_empty; repeat (700) tick; drain; end
        // --- coverage additions: modem status interrupts on every line ---
        wb_write(3'd3, 8'h03); wb_write(3'd1, 8'h08); wb_read(3'd6);             // only MS interrupt enabled
        for (n = 0; n < 8; n = n + 1) begin
            {in_cts_pad_i, in_dsr_pad_i, in_ri_pad_i, in_dcd_pad_i} = $random; repeat (3) tick;
            wb_read(3'd2); wb_read(3'd6); wb_read(3'd2);
        end
        wb_write(3'd1, 8'h0F);
        // --- register storm: random writes/reads at every address, DLAB on and off ---
        for (n = 0; n < 40; n = n + 1) begin
            wb_write($random % 8, $random); wb_read($random % 8); wb_read(3'd5); wb_read(3'd2);
        end
        wb_write(3'd3, 8'h83); wb_write(3'd0, 8'h01); wb_write(3'd1, 8'h00); wb_write(3'd3, 8'h03);
        wb_write(3'd4, 8'h00); wb_write(3'd2, 8'h07); wb_write(3'd1, 8'h0F);
        for (n = 0; n < 4; n = n + 1) send(8'h80 | $random); wait_tx_empty; repeat (300) tick; drain;
        send(8'hF0); repeat (60) tick;
        in_wb_rst_i = 1; tick; in_wb_rst_i = 0; repeat (3) tick;                // reset mid-character
        for (i = 0; i < 8; i = i + 1) wb_read(i);
        finish_test;
    end
