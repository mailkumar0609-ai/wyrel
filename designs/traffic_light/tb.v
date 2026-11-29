`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, ped = 0; reg [1:0] ml = 0; reg [3:0] mt = 0;
    wire [1:0] light; wire walk; integer errors = 0, i;
    traffic_light dut(.clk(clk), .rst(rst), .ped_req(ped), .light(light), .walk(walk));
    always #5 clk = ~clk;
    initial begin
        for (i = 0; i < 400; i = i + 1) begin
            @(negedge clk);
            rst = (i < 2) || (i == 300); ped = (i > 150) && ($random % 4 == 0);
            @(posedge clk); #1;
            if (rst) begin ml = 0; mt = 0; end
            else case (ml)
                0: if (mt == 5) begin ml = 1; mt = 0; end else mt = mt + 1;
                1: if (mt == 9 || (ped && mt >= 3)) begin ml = 2; mt = 0; end else mt = mt + 1;
                2: if (mt == 2) begin ml = 0; mt = 0; end else mt = mt + 1;
                default: begin ml = 0; mt = 0; end
            endcase
            if (light !== ml || walk !== (ml == 0)) errors = errors + 1;
        end
        if (errors == 0) $display("WYREL_PASS"); else $display("WYREL_FAIL %0d", errors);
        $finish;
    end
endmodule
