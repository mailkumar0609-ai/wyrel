    integer i; reg [7:0] hot [0:7];
    task access(input w, input [7:0] a, input [7:0] dat); begin
        in_req = 1; in_we = w; in_addr = a; in_wdata = dat; tick; in_req = 0;
        while (d_busy) tick;
        if ($random % 3 == 0) tick;
    end endtask
    initial begin
        hot[0] = 8'h00; hot[1] = 8'h04; hot[2] = 8'h41; hot[3] = 8'h45;   // conflicting tags
        hot[4] = 8'hFE; hot[5] = 8'h02; hot[6] = 8'hFF; hot[7] = 8'h83;
        in_rst = 1; tick; tick; in_rst = 0;
        access(0, 8'h00, 0); access(0, 8'h00, 0);                          // miss then hit
        access(1, 8'h00, 8'hC3); access(0, 8'h00, 0);                      // write hit updates line
        access(0, 8'h04, 0); access(0, 8'h00, 0);                          // conflict eviction
        access(1, 8'h09, 8'h11); access(0, 8'h09, 0);                      // write miss: no allocate
        for (i = 0; i < 1500; i = i + 1) begin
            if ($random % 4 == 0) access($random % 3 == 0, $random, $random);
            else access($random % 4 == 0, hot[$random & 7], $random);
            if (i == 1000) begin in_rst = 1; tick; in_rst = 0; end
        end
        finish_test;
    end
