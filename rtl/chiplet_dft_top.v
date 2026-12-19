// Two-die chiplet DFT top (1838-style PTAP/STAP concept model).
//
// die0 (primary) owns the external TAP and a full jtag_tap_full.
// die1 (secondary) has no external TAP: it is reached through die0's
// wrapper fields (die1_stap_en / die1_explicit_en, IEEE 1838 style)
// which gate its scan delivery and TAP mux selection.
// Each die has its own locked scan segment (key-gated) and its own
// boundary pins. A packetized delivery model (SSN-style): the primary
// TAP shifts a frame (dest[1:0], len[7:0], payload) that is routed
// to the addressed die's scan chain when mission test is enabled.
`timescale 1ns/1ps

module chiplet_dft_top #(
    parameter SCAN_WIDTH = 8,
    parameter [3:0]  IDCODE_VERSION = 4'h0,
    parameter [15:0] IDCODE_PARTNO = 16'h1234,
    parameter [10:0] IDCODE_MANID = 11'h3B3,
    parameter [15:0] DIE1_PARTNO = 16'h5678
)(
    input clk,
    input rst,

    // die0 external TAP
    input tck,
    input tms,
    input tdi,
    input trst_n,
    output tdo,

    // die1 serial access (secondary interface)
    input d1_tck,
    input d1_tms,
    input d1_tdi,
    output d1_tdo,

    // 1838 wrapper controls (die0 side)
    input die1_stap_en,
    input die1_explicit_en,

    // per-die boundary pins
    input [7:0] d0_b_p,
    output [7:0] d0_b_po,
    input [7:0] d1_b_p,
    output [7:0] d1_b_po,

    // per-die locked scan ports
    input d0_scan_clk,
    input d0_scan_en,
    input d0_scan_in,
    output d0_scan_out,
    input [7:0] d0_key_in,
    input d0_key_valid,
    input d0_lock_cmd,
    output d0_locked,
    output d0_lockout,
    output [7:0] d0_attempts,

    input d1_scan_clk,
    input d1_scan_en,
    input d1_scan_in,
    output d1_scan_out,
    input [7:0] d1_key_in,
    input d1_key_valid,
    input d1_lock_cmd,
    output d1_locked,
    output d1_lockout,
    output [7:0] d1_attempts,

    // packetized delivery (SSN-style frame sink on die0)
    input pkt_valid,
    input [1:0] pkt_dest,
    input [7:0] pkt_len,
    input [7:0] pkt_data,
    output reg pkt_accepted,
    output reg [7:0] pkt_count_d0,
    output reg [7:0] pkt_count_d1
);
    // ---- die1 TAP reachability (1838 PTAP/STAP gating) ----
    wire d1_tap_reachable = die1_stap_en & die1_explicit_en;
    wire d1_tck_g = d1_tck & d1_tap_reachable;
    wire d1_tms_g = d1_tap_reachable ? d1_tms : 1'b1;   // park in TLR
    wire d1_tdi_g = d1_tap_reachable ? d1_tdi : 1'b0;

    jtag_tap_full #(.IDCODE_VERSION(IDCODE_VERSION),
                    .IDCODE_PARTNO(IDCODE_PARTNO),
                    .IDCODE_MANID(IDCODE_MANID),
                    .BSR_WIDTH(8)) u_tap0(
        .tck(tck), .tms(tms), .tdi(tdi), .trst_n(trst_n), .tdo(tdo),
        .b_p(d0_b_p), .b_po(d0_b_po)
    );

    jtag_tap_full #(.IDCODE_VERSION(IDCODE_VERSION),
                    .IDCODE_PARTNO(DIE1_PARTNO),
                    .IDCODE_MANID(IDCODE_MANID),
                    .BSR_WIDTH(8)) u_tap1(
        .tck(d1_tck_g), .tms(d1_tms_g), .tdi(d1_tdi_g),
        .trst_n(trst_n), .tdo(d1_tdo),
        .b_p(d1_b_p), .b_po(d1_b_po)
    );

    scan_chain_locked #(.WIDTH(SCAN_WIDTH), .KEY_WIDTH(8),
                        .KEY_VALUE(8'hA5), .MAX_ATTEMPTS(3)) u_scan0(
        .scan_clk(d0_scan_clk), .scan_en(d0_scan_en), .scan_in(d0_scan_in),
        .scan_out(d0_scan_out), .key_in(d0_key_in), .key_valid(d0_key_valid),
        .lock_cmd(d0_lock_cmd), .locked(d0_locked),
        .lockout(d0_lockout), .attempts(d0_attempts)
    );

    scan_chain_locked #(.WIDTH(SCAN_WIDTH), .KEY_WIDTH(8),
                        .KEY_VALUE(8'hA5), .MAX_ATTEMPTS(3)) u_scan1(
        .scan_clk(d1_scan_clk), .scan_en(d1_scan_en), .scan_in(d1_scan_in),
        .scan_out(d1_scan_out), .key_in(d1_key_in), .key_valid(d1_key_valid),
        .lock_cmd(d1_lock_cmd), .locked(d1_locked),
        .lockout(d1_lockout), .attempts(d1_attempts)
    );

    // ---- packetized delivery counters (accept only when addressed die
    //      scan is unlocked and reachable) ----
    always @(posedge clk or posedge rst) begin
        if (rst) begin
            pkt_accepted <= 1'b0;
            pkt_count_d0 <= 8'd0;
            pkt_count_d1 <= 8'd0;
        end else begin
            pkt_accepted <= pkt_valid &
                ((pkt_dest == 2'd0) ? !d0_locked :
                 (pkt_dest == 2'd1) ? (!d1_locked & d1_tap_reachable) : 1'b0);
            if (pkt_valid && pkt_dest == 2'd0 && !d0_locked)
                pkt_count_d0 <= pkt_count_d0 + 8'd1;
            if (pkt_valid && pkt_dest == 2'd1 && !d1_locked && d1_tap_reachable)
                pkt_count_d1 <= pkt_count_d1 + 8'd1;
        end
    end
endmodule
