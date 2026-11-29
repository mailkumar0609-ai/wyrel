// 4-digit combination lock; 3 wrong codes -> lockout for 1000 cycles; code can be changed when unlocked
module combo_lock (
    input  wire       clk,
    input  wire       rst,
    input  wire       key_valid,
    input  wire [3:0] key,
    input  wire       set_mode,
    output reg        unlocked,
    output reg        locked_out,
    output reg  [1:0] fails
);
    reg [15:0] code, entry;
    reg [1:0]  n;
    reg [9:0]  lock_timer;
    reg        setting;
    always @(posedge clk) begin
        if (rst) begin
            code <= 16'h1234; entry <= 16'h0000; n <= 2'd0; unlocked <= 1'b0;
            locked_out <= 1'b0; fails <= 2'd0; lock_timer <= 10'd0; setting <= 1'b0;
        end else if (locked_out) begin
            if (lock_timer == 10'd0) locked_out <= 1'b0;
            else lock_timer <= lock_timer - 10'd1;
        end else if (unlocked && set_mode && !setting) begin
            setting <= 1'b1; n <= 2'd0;
        end else if (key_valid) begin
            entry <= {entry[11:0], key};
            n <= n + 2'd1;
            if (n == 2'd3) begin
                if (setting) begin
                    code <= {entry[11:0], key}; setting <= 1'b0; unlocked <= 1'b0;
                end else if ({entry[11:0], key} == code) begin
                    unlocked <= 1'b1; fails <= 2'd0;
                end else begin
                    unlocked <= 1'b0;
                    if (fails == 2'd2) begin
                        locked_out <= 1'b1; lock_timer <= 10'd999; fails <= 2'd0;
                    end else
                        fails <= fails + 2'd1;
                end
            end
        end
    end
endmodule
