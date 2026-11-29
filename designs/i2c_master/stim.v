    // ---- I2C bus: open-drain lines with pull-ups, driven by the DUT and the slave model ----
    tri1 scl, sda;
    assign scl = d_scl_padoen_o ? 1'bz : d_scl_pad_o;
    assign sda = d_sda_padoen_o ? 1'bz : d_sda_pad_o;
    i2c_slave_model #(7'h10) slave (.scl(scl), .sda(sda));
    always @(*) begin in_scl_pad_i = scl; in_sda_pad_i = sda; end

    // ---- Wishbone bus helpers ----
    reg [7:0] rd; integer i, n, guard;
    task wb_write(input [2:0] a, input [7:0] v); begin
        in_wb_adr_i = a; in_wb_dat_i = v; in_wb_we_i = 1; in_wb_stb_i = 1; in_wb_cyc_i = 1;
        tick; while (!d_wb_ack_o) tick;
        tick;                                   // the write lands on the edge where ack is high
        in_wb_we_i = 0; in_wb_stb_i = 0; in_wb_cyc_i = 0;
    end endtask
    task wb_read(input [2:0] a); begin
        in_wb_adr_i = a; in_wb_we_i = 0; in_wb_stb_i = 1; in_wb_cyc_i = 1;
        tick; while (!d_wb_ack_o) tick;
        rd = d_wb_dat_o; in_wb_stb_i = 0; in_wb_cyc_i = 0; tick;
    end endtask
    task wait_tip; begin       // wait for the command to finish: TIP = 0 and IF = 1
        guard = 0; wb_read(3'd4);
        while (!(rd[1] == 1'b0 && rd[0] == 1'b1) && guard < 4000) begin wb_read(3'd4); guard = guard + 1; end
    end endtask
    // register map: 0 PRERlo, 1 PRERhi, 2 CTR, 3 TXR/RXR, 4 CR/SR
    task xfer(input [7:0] data, input [7:0] cmd); begin
        wb_write(3'd3, data); wb_write(3'd4, cmd); wait_tip; wb_write(3'd4, 8'h01);   // IACK
    end endtask
    task write_mem(input [7:0] adr, input [7:0] v); begin
        xfer({7'h10, 1'b0}, 8'h90);      // STA | WR
        xfer(adr, 8'h10);                // WR
        xfer(v, 8'h50);                  // WR | STO
    end endtask
    task read_mem(input [7:0] adr); begin
        xfer({7'h10, 1'b0}, 8'h90);
        xfer(adr, 8'h10);
        xfer({7'h10, 1'b1}, 8'h90);      // repeated start, read
        wb_write(3'd4, 8'h68); wait_tip; // RD | ACK(=NACK) | STO
        wb_read(3'd3); wb_write(3'd4, 8'h01);
    end endtask

    initial begin
        in_arst_i = 0; in_wb_rst_i = 1; tick; tick; in_wb_rst_i = 0; tick;
        for (i = 0; i < 8; i = i + 1) wb_read(i);                           // reset values
        wb_write(3'd0, 8'h09); wb_write(3'd1, 8'h00);                       // prescale = 9
        wb_read(3'd0); wb_read(3'd1);
        wb_write(3'd2, 8'hC0); wb_read(3'd2);                               // core + irq enable
        write_mem(8'h01, 8'hA5); write_mem(8'h02, 8'h5A);
        read_mem(8'h01); read_mem(8'h02);
        xfer({7'h33, 1'b0}, 8'h90); xfer(8'h00, 8'h50);                     // no such slave: NACK, then stop
        wb_write(3'd4, 8'h90);                                              // start without waiting...
        repeat (20) tick; wb_read(3'd4); wait_tip; wb_write(3'd4, 8'h41);   // ...then stop + IACK
        wait_tip;
        wb_write(3'd2, 8'h80);                                              // irq off
        for (n = 0; n < 6; n = n + 1) begin write_mem(n, $random); read_mem(n); end
        wb_write(3'd2, 8'h00); wb_write(3'd0, 8'h13); wb_write(3'd2, 8'h80); xfer({7'h10, 1'b0}, 8'h90); xfer(8'h07, 8'h50);   // other prescale
        wb_write(3'd2, 8'h00); wb_write(3'd0, 8'h55); wb_read(3'd0);        // writes to PRER while disabled
        // --- coverage additions: resets in the middle of activity (async and sync) ---
        wb_write(3'd0, 8'h09); wb_write(3'd1, 8'h00); wb_write(3'd2, 8'hC0);
        wb_write(3'd3, {7'h10, 1'b0}); wb_write(3'd4, 8'h90); repeat (37) tick;
        in_arst_i = 1; tick; tick; in_arst_i = 0; tick;                    // async reset mid-transfer
        for (i = 0; i < 8; i = i + 1) wb_read(i);
        wb_write(3'd0, 8'h09); wb_write(3'd2, 8'hC0); write_mem(8'h03, 8'h3C); read_mem(8'h03);
        wb_write(3'd3, {7'h10, 1'b0}); wb_write(3'd4, 8'h90); repeat (61) tick;
        in_wb_rst_i = 1; tick; in_wb_rst_i = 0; tick;                       // sync reset mid-transfer
        for (i = 0; i < 8; i = i + 1) wb_read(i);
        // --- register storm: every address, random data, read back ---
        for (n = 0; n < 40; n = n + 1) begin
            wb_write($random & 3'd3, $random); wb_read($random); wb_read(3'd4);
        end
        wb_write(3'd2, 8'h00); wb_write(3'd0, 8'h0C); wb_write(3'd1, 8'h00); wb_write(3'd2, 8'hC0);
        for (n = 0; n < 4; n = n + 1) begin write_mem(n, ~(8'h11 * n)); read_mem(n); end
        wb_write(3'd4, 8'h80); repeat (300) tick; wb_read(3'd4);            // START with nothing to send
        wb_write(3'd4, 8'h40); wait_tip; wb_write(3'd4, 8'h01); wb_read(3'd4);
        finish_test;
    end
