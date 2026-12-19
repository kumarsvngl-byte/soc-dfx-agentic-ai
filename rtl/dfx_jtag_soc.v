// SoC wrapped with a full IEEE 1149.1 TAP (u_jtag_full) for the JTAG
// paper: boundary pins b_p (PI, driven by TB) / b_po (PO, driven by
// EXTEST update latch or transparent PI otherwise) are top-level ports
// so cocotb can drive/obseve the boundary-scan register directly.
`timescale 1ns/1ps

module dfx_jtag_soc #(
    parameter SCAN_WIDTH = 8,
    parameter [3:0]  IDCODE_VERSION = 4'h0,
    parameter [15:0] IDCODE_PARTNO = 16'h1234,
    parameter [10:0] IDCODE_MANID = 11'h3B3
)(
    input clk,
    input rst,

    input uart_rx,
    output uart_tx,

    input spi_mosi,
    output spi_miso,

    input tck,
    input tms,
    input tdi,
    input trst_n,
    output tdo,

    input [7:0] b_p,
    output [7:0] b_po,

    input scan_clk,
    input scan_en,
    input scan_in,
    output scan_out,
    input test_mode
);
    wire unused_tdo;
    soc_top u_soc(
        .clk(clk), .rst(rst),
        .uart_rx(uart_rx), .uart_tx(uart_tx),
        .spi_mosi(spi_mosi), .spi_miso(spi_miso),
        .tck(tck), .tms(tms), .tdi(tdi), .tdo(unused_tdo)
    );

    jtag_tap_full #(.IDCODE_VERSION(IDCODE_VERSION),
                    .IDCODE_PARTNO(IDCODE_PARTNO),
                    .IDCODE_MANID(IDCODE_MANID),
                    .BSR_WIDTH(8)) u_jtag_full(
        .tck(tck), .tms(tms), .tdi(tdi), .trst_n(trst_n), .tdo(tdo),
        .b_p(b_p), .b_po(b_po)
    );

    scan_chain #(.WIDTH(SCAN_WIDTH)) u_scan(
        .scan_clk(scan_clk), .scan_en(scan_en),
        .scan_in(scan_in), .scan_out(scan_out)
    );

    wire _unused = test_mode;

endmodule
