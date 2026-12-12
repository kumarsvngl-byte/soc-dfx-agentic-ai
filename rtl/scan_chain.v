module scan_chain #(parameter WIDTH = 8) (
    input scan_clk,
    input scan_en,
    input scan_in,
    output scan_out
);

reg [WIDTH-1:0] scan_reg;

always @(posedge scan_clk) begin

    if(scan_en)
        scan_reg <= {scan_in, scan_reg[WIDTH-1:1]};

end

assign scan_out = scan_reg[0];

endmodule
