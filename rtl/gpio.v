module gpio(
    input clk,
    input rst,
    output reg [7:0] gpio_data
);

always @(posedge clk) begin

    if(rst)
        gpio_data <= 0;
    else
        gpio_data <= gpio_data + 1;

end

endmodule
