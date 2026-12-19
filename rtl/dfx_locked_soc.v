// DFx-wrapped SoC with a key-gated (locked) scan segment (u_scan).
// Same functional SoC as dfx_wrapped_soc; the scan chain is replaced by
// scan_chain_locked so the security prototype is measured end-to-end
// in cocotb (wrong-key rejection, lockout, unlock, shift/readout).
`timescale 1ns/1ps

module dfx_locked_soc #(
    parameter SCAN_WIDTH = 8,
    parameter KEY_WIDTH = 8,
    parameter KEY_VALUE = 165,          // 8'hA5
    parameter MAX_ATTEMPTS = 3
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
    output tdo,

    // locked-scan ports
    input scan_clk,
    input scan_en,
    input scan_in,
    output scan_out,
    input [KEY_WIDTH-1:0] key_in,
    input key_valid,
    input lock_cmd,
    output locked,
    output lockout,
    output [7:0] attempts,
    input test_mode
);

    soc_top u_soc(
        .clk(clk), .rst(rst),
        .uart_rx(uart_rx), .uart_tx(uart_tx),
        .spi_mosi(spi_mosi), .spi_miso(spi_miso),
        .tck(tck), .tms(tms), .tdi(tdi), .tdo(tdo)
    );

    scan_chain_locked #(
        .WIDTH(SCAN_WIDTH),
        .KEY_WIDTH(KEY_WIDTH),
        .KEY_VALUE(KEY_VALUE),
        .MAX_ATTEMPTS(MAX_ATTEMPTS)
    ) u_scan(
        .scan_clk(scan_clk),
        .scan_en(scan_en),
        .scan_in(scan_in),
        .scan_out(scan_out),
        .key_in(key_in),
        .key_valid(key_valid),
        .lock_cmd(lock_cmd),
        .locked(locked),
        .lockout(lockout),
        .attempts(attempts)
    );

    wire _unused = test_mode;

endmodule
