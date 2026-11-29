// Frame synchroniser with +/-1 cycle window, lock after 3 on-time syncs, unlock after 2 misses
module frame_sync (
    input  wire       clk,
    input  wire       rst,
    input  wire       sync,
    input  wire [5:0] period,
    output reg        locked,
    output reg        frame_start,
    output reg  [1:0] good,
    output reg  [1:0] bad
);
    reg  [6:0] cnt;
    wire [6:0] p      = {1'b0, period};
    wire       ontime = sync && (cnt + 7'd1 >= p) && (cnt <= p + 7'd1);
    wire       early  = sync && !ontime;
    wire       tmo    = !sync && (cnt == p + 7'd1);
    always @(posedge clk) begin
        if (rst) begin
            locked <= 1'b0; frame_start <= 1'b0; good <= 2'd0; bad <= 2'd0; cnt <= 7'd0;
        end else begin
            frame_start <= 1'b0;
            if (!locked) begin
                if (ontime) begin
                    cnt <= 7'd0;
                    if (good == 2'd2) begin
                        locked <= 1'b1; good <= 2'd0; bad <= 2'd0; frame_start <= 1'b1;
                    end else
                        good <= good + 2'd1;
                end else if (early || tmo) begin
                    cnt <= 7'd0; good <= 2'd0;
                end else
                    cnt <= cnt + 7'd1;
            end else begin
                if (ontime) begin
                    cnt <= 7'd0; bad <= 2'd0; frame_start <= 1'b1;
                end else if (tmo) begin
                    cnt <= 7'd0;
                    if (bad == 2'd1) begin
                        locked <= 1'b0; bad <= 2'd0;
                    end else begin
                        bad <= bad + 2'd1; frame_start <= 1'b1;
                    end
                end else
                    cnt <= cnt + 7'd1;
            end
        end
    end
endmodule
