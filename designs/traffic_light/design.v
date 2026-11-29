// Traffic light controller with pedestrian request
module traffic_light (
    input  wire       clk,
    input  wire       rst,
    input  wire       ped_req,
    output reg  [1:0] light,
    output wire       walk
);
    localparam RED = 2'd0, GREEN = 2'd1, YELLOW = 2'd2;
    reg [3:0] t;
    assign walk = (light == RED);
    always @(posedge clk) begin
        if (rst) begin
            light <= RED; t <= 4'd0;
        end else begin
            case (light)
                RED:     if (t == 4'd5) begin light <= GREEN; t <= 4'd0; end else t <= t + 4'd1;
                GREEN:   if (t == 4'd9 || (ped_req && t >= 4'd3)) begin light <= YELLOW; t <= 4'd0; end else t <= t + 4'd1;
                YELLOW:  if (t == 4'd2) begin light <= RED; t <= 4'd0; end else t <= t + 4'd1;
                default: begin light <= RED; t <= 4'd0; end
            endcase
        end
    end
endmodule
