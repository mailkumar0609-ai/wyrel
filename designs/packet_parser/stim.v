    integer p, j, len; reg [7:0] cs, b;
    task send_byte(input [7:0] v); begin
        in_in_valid = 1; in_in_byte = v; tick;
        if ($random % 5 == 0) begin in_in_valid = 0; in_in_byte = $random; tick; end   // idle gaps
    end endtask
    task send_pkt(input integer l, input integer corrupt); begin
        send_byte(8'h7E); send_byte(l[7:0]); cs = l[7:0];
        for (j = 0; j < l; j = j + 1) begin b = $random; cs = cs + b; send_byte(b); end
        send_byte(corrupt ? cs ^ (8'd1 << ($random & 7)) : cs);
    end endtask
    initial begin
        in_rst = 1; tick; tick; in_rst = 0;
        for (p = 0; p < 15; p = p + 1) send_pkt(p + 1, 0);              // every legal length
        send_byte(8'h7E); send_byte(8'd0);                                // len 0 -> error
        send_byte(8'h7E); send_byte(8'd16);                               // len 16 -> error
        send_byte(8'h7E); send_byte(8'd15); for (j = 0; j < 15; j = j + 1) send_byte(8'hFF); send_byte(8'h0E); // wraparound sum
        for (p = 0; p < 600; p = p + 1) begin
            case ($random & 7)
                0: send_pkt(($random & 15) % 15 + 1, 1);                   // bad checksum
                1: begin send_byte(8'h7E); send_byte(8'd16 + ($random & 127)); end
                2: send_byte($random);                                    // noise
                default: send_pkt(($random & 15) % 15 + 1, 0);
            endcase
            if (p == 300) begin in_rst = 1; tick; in_rst = 0; end
        end
        finish_test;
    end
