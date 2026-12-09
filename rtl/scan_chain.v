module scan_chain(
    input scan_clk,
    input scan_en,
    input scan_in,
    output scan_out
);

reg [7:0] scan_reg;

always @(posedge scan_clk) begin

    if(scan_en)
        scan_reg <= {scan_in, scan_reg[7:1]};

end

assign scan_out = scan_reg[0];

endmodule
