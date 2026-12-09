module timer(
    input clk,
    input rst,
    output reg irq
);

reg [7:0] counter;

always @(posedge clk) begin

    if(rst) begin
        counter <= 0;
        irq <= 0;
    end
    else begin

        counter <= counter + 1;

        if(counter == 8'hFF)
            irq <= 1;
        else
            irq <= 0;

    end

end

endmodule
