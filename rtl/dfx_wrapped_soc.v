// DFx-wrapped SoC: functional soc_top + an embedded scan chain (u_scan).
//
// This is the DFT insertion point verified by the DFx testbench:
//   - u_soc  : the existing functional design (../rtl/soc_top.v)
//   - u_scan : 8-flop scan chain exposed on scan_clk/scan_en/scan_in/scan_out
//   - test_mode : TB-visible mode flag (in a production flow it would mux
//                 flops between functional and scan paths; here the TB
//                 checks scan operation independent of functional traffic).
`timescale 1ns/1ps

module dfx_wrapped_soc(
    input clk,
    input rst,

    input uart_rx,
    output uart_tx,

    input spi_mosi,
    output spi_miso,

    input tck,
    input tms,
    input tdi,
    output tdo,

    // DFx / scan ports
    input scan_clk,
    input scan_en,
    input scan_in,
    output scan_out,
    input test_mode
);

    soc_top u_soc(
        .clk(clk), .rst(rst),
        .uart_rx(uart_rx), .uart_tx(uart_tx),
        .spi_mosi(spi_mosi), .spi_miso(spi_miso),
        .tck(tck), .tms(tms), .tdi(tdi), .tdo(tdo)
    );

    scan_chain u_scan(
        .scan_clk(scan_clk),
        .scan_en(scan_en),
        .scan_in(scan_in),
        .scan_out(scan_out)
    );

    wire _unused = test_mode;

endmodule
