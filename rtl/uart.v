module uart(
input clk,
input rst,
input rx,
output reg tx
);
always @(posedge clk) begin
if(rst)
tx <= 1'b1;
else
tx <= rx;
end
endmodule
