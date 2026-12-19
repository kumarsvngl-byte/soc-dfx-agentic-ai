// Key-gated (locked) scan segment: a locking-SIB-style prototype.
//
// Behaviour (scan_clk domain):
//   * Powers up LOCKED: scan_en shifts are blocked and scan_out reads 0.
//   * lock_cmd (security controller): relock, clear attempts + lockout.
//   * key_valid pulse with key_in == KEY_VALUE: unlock (attempts cleared).
//   * Wrong key: attempts++; at MAX_ATTEMPTS wrong attempts the segment
//     enters lockout and further keys are ignored until lock_cmd.
//   * While unlocked, behaves exactly like scan_chain (WIDTH flops).
// Parameters are compile-time overridable, e.g.
//   -Pdfx_locked_soc.KEY_WIDTH=8 -Pdfx_locked_soc.MAX_ATTEMPTS=255
`timescale 1ns/1ps

module scan_chain_locked #(
    parameter WIDTH = 8,
    parameter KEY_WIDTH = 8,
    parameter KEY_VALUE = 8'hA5,
    parameter MAX_ATTEMPTS = 3
)(
    input scan_clk,
    input scan_en,
    input scan_in,
    output scan_out,
    input [KEY_WIDTH-1:0] key_in,
    input key_valid,
    input lock_cmd,
    output reg locked,
    output reg lockout,
    output reg [7:0] attempts
);

    localparam [KEY_WIDTH-1:0] EXPECTED_KEY = KEY_VALUE;

    reg [WIDTH-1:0] scan_reg;

    initial begin
        locked = 1'b1;      // locked at power-up (simulation-friendly)
        lockout = 1'b0;
        attempts = 8'd0;
    end

    always @(posedge scan_clk) begin
        if (lock_cmd) begin
            locked <= 1'b1;
            lockout <= 1'b0;
            attempts <= 8'd0;
        end else if (key_valid && locked && !lockout) begin
            if (key_in == EXPECTED_KEY) begin
                locked <= 1'b0;
                attempts <= 8'd0;
            end else begin
                attempts <= attempts + 8'd1;
                if (attempts + 8'd1 >= MAX_ATTEMPTS[7:0])
                    lockout <= 1'b1;
            end
        end else if (!locked && scan_en) begin
            scan_reg <= {scan_in, scan_reg[WIDTH-1:1]};
        end
    end

    assign scan_out = locked ? 1'b0 : scan_reg[0];

endmodule
