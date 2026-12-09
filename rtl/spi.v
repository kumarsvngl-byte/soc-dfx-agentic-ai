module spi(
    input clk,
    input rst,
    input mosi,
    output reg miso
);

always @(posedge clk) begin

    if(rst)
        miso <= 0;
    else
        miso <= mosi;

end

endmodule
