// SPI master, mode 0, 8-bit, MSB first, sclk = clk/2
module spi_master (
    input  wire       clk,
    input  wire       rst,
    input  wire       start,
    input  wire [7:0] tx_data,
    input  wire       miso,
    output reg        sclk,
    output reg        mosi,
    output reg        cs_n,
    output reg  [7:0] rx_data,
    output reg        done
);
    reg [7:0] tx_sh, rx_sh;
    reg [3:0] cnt;
    reg       active;
    always @(posedge clk) begin
        if (rst) begin
            sclk <= 1'b0; mosi <= 1'b0; cs_n <= 1'b1; rx_data <= 8'd0; done <= 1'b0;
            tx_sh <= 8'd0; rx_sh <= 8'd0; cnt <= 4'd0; active <= 1'b0;
        end else begin
            done <= 1'b0;
            if (!active) begin
                if (start) begin
                    active <= 1'b1; cs_n <= 1'b0; tx_sh <= tx_data; mosi <= tx_data[7];
                    cnt <= 4'd0; sclk <= 1'b0;
                end
            end else if (!sclk) begin
                sclk  <= 1'b1;
                rx_sh <= {rx_sh[6:0], miso};
            end else begin
                sclk <= 1'b0;
                cnt  <= cnt + 4'd1;
                if (cnt == 4'd7) begin
                    active <= 1'b0; cs_n <= 1'b1; done <= 1'b1; rx_data <= rx_sh;
                end else begin
                    tx_sh <= {tx_sh[6:0], 1'b0};
                    mosi  <= tx_sh[6];
                end
            end
        end
    end
endmodule
