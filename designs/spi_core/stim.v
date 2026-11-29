    // loopback: MOSI is wired back to MISO, so every transfer must read back what it sent
    always @(*) in_miso_pad_i = d_mosi_pad_o;
    reg [31:0] rd; integer i, n, guard;
    task wb_write(input [4:0] a, input [31:0] v, input [3:0] sel); begin
        in_wb_adr_i = a; in_wb_dat_i = v; in_wb_sel_i = sel; in_wb_we_i = 1; in_wb_stb_i = 1; in_wb_cyc_i = 1;
        tick; while (!d_wb_ack_o) tick;
        tick; in_wb_we_i = 0; in_wb_stb_i = 0; in_wb_cyc_i = 0;
    end endtask
    task wb_read(input [4:0] a); begin
        in_wb_adr_i = a; in_wb_we_i = 0; in_wb_sel_i = 4'hF; in_wb_stb_i = 1; in_wb_cyc_i = 1;
        tick; while (!d_wb_ack_o) tick;
        rd = d_wb_dat_o; in_wb_stb_i = 0; in_wb_cyc_i = 0; tick;
    end endtask
    task wait_done; begin
        guard = 0; wb_read(5'h10);
        while (rd[8] && guard < 3000) begin wb_read(5'h10); guard = guard + 1; end
    end endtask
    // registers (byte address): RX/TX 0x00-0x0C, CTRL 0x10, DIVIDER 0x14, SS 0x18
    task xfer(input [31:0] tx0, input [31:0] tx1, input [6:0] len, input [5:0] mode); begin
        // mode = {ASS, IE, LSB, TX_NEG, RX_NEG} in CTRL bits 13..9
        wb_write(5'h00, tx0, 4'hF); wb_write(5'h04, tx1, 4'hF);
        wb_write(5'h10, {18'd0, mode[4:0], 1'b0, 1'b0, len}, 4'hF);          // configure
        wb_write(5'h10, {18'd0, mode[4:0], 1'b1, 1'b0, len}, 4'hF);          // GO
        wb_write(5'h10, 32'h0000_0000, 4'hF);                                  // ignored while busy
        wait_done;
        wb_read(5'h00); wb_read(5'h04); wb_read(5'h08); wb_read(5'h0C); wb_read(5'h10);
    end endtask
    initial begin
        in_wb_rst_i = 1; tick; tick; in_wb_rst_i = 0; tick;
        for (i = 0; i < 8; i = i + 1) wb_read(i * 4);                            // reset values
        wb_write(5'h14, 32'h0000_0001, 4'hF); wb_write(5'h18, 32'h0000_0001, 4'hF);
        xfer(32'h0000_00A5, 0, 7'd8, 5'b00010);                                  // 8 bits, TX on negedge
        xfer(32'h0000_00A5, 0, 7'd8, 5'b00001);                                  // RX on negedge
        xfer(32'h0000_00A5, 0, 7'd8, 5'b00110);                                  // LSB first
        xfer(32'h0000_0001, 0, 7'd1, 5'b00010);                                  // 1 bit
        xfer(32'hDEAD_BEEF, 32'h1234_5678, 7'd40, 5'b10010);                      // 40 bits, auto slave select
        xfer(32'hCAFE_F00D, 32'h0BAD_F00D, 7'd0, 5'b01010);                      // 128 bits, irq enabled
        wb_write(5'h18, 32'h0000_00A5, 4'hF); wb_write(5'h14, 32'h0000_0003, 4'hF);
        xfer(32'h5A5A_5A5A, 0, 7'd32, 5'b00010);
        wb_write(5'h00, 32'h1122_3344, 4'b0101);                                 // byte-select writes
        wb_read(5'h00);
        wb_write(5'h14, 32'h0000_0000, 4'hF);                                    // fastest divider
        for (n = 0; n < 12; n = n + 1) xfer($random, $random, $random, $random);
        // --- coverage additions: every byte lane of every register, read back ---
        wb_write(5'h14, 32'h0000_0001, 4'hF);
        for (n = 0; n < 16; n = n + 1) begin
            wb_write(5'h00, $random, n[3:0]); wb_write(5'h04, $random, n[3:0]);
            wb_write(5'h08, $random, n[3:0]); wb_write(5'h0C, $random, n[3:0]);
            wb_read(5'h00); wb_read(5'h04); wb_read(5'h08); wb_read(5'h0C);
            wb_write(5'h14, $random, n[3:0]); wb_read(5'h14);
            wb_write(5'h18, $random, n[3:0]); wb_read(5'h18);
            wb_write(5'h10, $random & 32'hFFFF_FEFF, n[3:0]); wb_read(5'h10);   // no GO
        end
        wb_write(5'h14, 32'h0000_0002, 4'hF); wb_write(5'h18, 32'h0000_0003, 4'hF);
        wb_write(5'h00, 32'h89AB_CDEF, 4'hF); wb_write(5'h10, 32'h0000_0120, 4'hF);  // 32 bits, GO
        for (n = 0; n < 4; n = n + 1) begin                                   // writes while busy are ignored
            wb_write(n * 4, 32'hFFFF_FFFF, 4'hF); wb_write(5'h14, 32'h0, 4'hF); wb_write(5'h18, 32'h0, 4'hF);
        end
        wait_done; wb_read(5'h00); wb_read(5'h14); wb_read(5'h18);
        wb_write(5'h10, 32'h0000_0110, 4'hF); repeat (9) tick;
        in_wb_rst_i = 1; tick; in_wb_rst_i = 0; tick;                         // reset mid-transfer
        for (i = 0; i < 8; i = i + 1) wb_read(i * 4);
        for (n = 0; n < 6; n = n + 1) xfer($random, $random, $random, $random);
        finish_test;
    end
