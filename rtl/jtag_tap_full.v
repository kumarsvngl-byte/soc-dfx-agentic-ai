// Full IEEE Std 1149.1 TAP controller (16 states) + instruction/data
// registers + boundary-scan register. Simplified but standard-faithful:
//
//   States: TLR, RTI, Select-DR, Capture-DR, Shift-DR, Exit1-DR,
//           Pause-DR, Exit2-DR, Update-DR,
//           Select-IR, Capture-IR, Shift-IR, Exit1-IR, Pause-IR,
//           Exit2-IR, Update-IR
//   Instructions (5-bit IR, capture value ...01):
//     IDCODE=5'b00001 (reset default), BYPASS=5'b11111,
//     SAMPLE=5'b00010, PRELOAD=5'b00010 (same opcode, grouped here),
//     EXTEST=5'b00000
//   DRs: IDCODE register (32-bit), BYPASS register (1-bit),
//        boundary-scan register (BSR): SAMPLE->capture pins, PRELOAD->shift
//        only, EXTEST->capture pins + drive outputs from update latch.
//   boundary pins: b_p[7:0] PI (pin inputs), b_po[7:0] PO (pin outputs).
//   TDO changes on falling edge of TCK; IR update on falling edge.
`timescale 1ns/1ps

module jtag_tap_full #(
    // IEEE 1149.1 device identification register fields:
    //   [31:28] VERSION, [27:12] PART NUMBER, [11:1] MANUFACTURER ID
    //   (JEDEC JEP106), [0] = 1 (required).
    parameter [3:0]  IDCODE_VERSION = 4'h0,
    parameter [15:0] IDCODE_PARTNO = 16'h1234,
    parameter [10:0] IDCODE_MANID  = 11'h3B3,   // placeholder (not a JEDEC assignment)
    parameter BSR_WIDTH = 8
)(

    input tck,
    input tms,
    input tdi,
    input trst_n,
    output reg tdo,
    input [BSR_WIDTH-1:0] b_p,
    output wire [BSR_WIDTH-1:0] b_po
);
    localparam [3:0]
        TLR=4'b1111, RTI=4'b1100, SELDR=4'b0111, CAPDR=4'b0110,
        SHIFTDR=4'b0010, EXIT1DR=4'b0001, PAUSEDR=4'b0011,
        EXIT2DR=4'b0000, UPDTDR=4'b0101, SELIR=4'b0100,
        CAPIR=4'b1110, SHIFTIR=4'b1010, EXIT1IR=4'b1001,
        PAUSEIR=4'b1011, EXIT2IR=4'b1000, UPDTIR=4'b1101;

    localparam [4:0] IR_EXTEST=5'b00000, IR_IDCODE=5'b00001,
                     IR_SAMPLE=5'b00010, IR_BYPASS=5'b11111;

    reg [3:0] state;
    reg [4:0] ir_shift, ir_latch;
    reg [31:0] idcode_reg;
    reg bypass_reg;
    reg [BSR_WIDTH-1:0] bsr_shift, bsr_update;

    wire shift_ir = (state == SHIFTIR);
    wire shift_dr = (state == SHIFTDR);
    wire capture_ir = (state == CAPIR);
    wire capture_dr = (state == CAPDR);
    wire update_ir = (state == UPDTIR);
    wire update_dr = (state == UPDTDR);

    wire [31:0] idcode_register =
        {IDCODE_VERSION, IDCODE_PARTNO, IDCODE_MANID, 1'b1};

    // selected DR serial output (bit0 first)
    reg sel_out;
    always @* begin
        case (ir_latch)
            IR_IDCODE: sel_out = idcode_reg[0];
            IR_BYPASS: sel_out = bypass_reg;
            IR_SAMPLE, IR_EXTEST: sel_out = bsr_shift[0];
            default: sel_out = bypass_reg;
        endcase
    end

    assign b_po = (ir_latch == IR_EXTEST) ? bsr_update : b_p;

    // next-state logic (standard TMS transitions)
    reg [3:0] next_state;
    always @* begin
        case (state)
            TLR:     next_state = tms ? TLR : RTI;
            RTI:     next_state = tms ? SELDR : RTI;
            SELDR:   next_state = tms ? SELIR : CAPDR;
            CAPDR:   next_state = tms ? EXIT1DR : SHIFTDR;
            SHIFTDR: next_state = tms ? EXIT1DR : SHIFTDR;
            EXIT1DR: next_state = tms ? UPDTDR : PAUSEDR;
            PAUSEDR: next_state = tms ? EXIT2DR : PAUSEDR;
            EXIT2DR: next_state = tms ? UPDTDR : SHIFTDR;
            UPDTDR:  next_state = tms ? SELDR : RTI;
            SELIR:   next_state = tms ? TLR : CAPIR;
            CAPIR:   next_state = tms ? EXIT1IR : SHIFTIR;
            SHIFTIR: next_state = tms ? EXIT1IR : SHIFTIR;
            EXIT1IR: next_state = tms ? UPDTIR : PAUSEIR;
            PAUSEIR: next_state = tms ? EXIT2IR : PAUSEIR;
            EXIT2IR: next_state = tms ? UPDTIR : SHIFTIR;
            UPDTIR:  next_state = tms ? SELDR : RTI;
            default: next_state = TLR;
        endcase
    end

    // rising-edge register updates
    always @(posedge tck or negedge trst_n) begin
        if (!trst_n) begin
            state <= TLR;
            ir_latch <= IR_IDCODE;
        end else begin
            state <= next_state;
            if (capture_ir)
                ir_shift <= {3'b111, 2'b01};   // ...01 pattern
            else if (shift_ir)
                ir_shift <= {tdi, ir_shift[4:1]};
            if (capture_dr) begin
                idcode_reg <= idcode_register;
                if (ir_latch == IR_SAMPLE || ir_latch == IR_EXTEST)
                    bsr_shift <= b_p;
            end else if (shift_dr) begin
                idcode_reg <= {tdi, idcode_reg[31:1]};
                bypass_reg <= tdi;
                bsr_shift <= {tdi, bsr_shift[BSR_WIDTH-1:1]};
            end
        end
    end

    // falling-edge: IR update latch + BSR update latch + TDO drive
    always @(negedge tck or negedge trst_n) begin
        if (!trst_n) begin
            tdo <= 1'b0;
        end else begin
            if (update_ir)
                ir_latch <= ir_shift;
            if (update_dr && (ir_latch == IR_EXTEST || ir_latch == IR_SAMPLE))
                bsr_update <= bsr_shift;
            if (shift_ir)
                tdo <= ir_shift[0];
            else if (shift_dr)
                tdo <= sel_out;
            else
                tdo <= 1'b0;
        end
    end

    // power-up state for simulation (standard: TLR on power-up)
    initial begin
        state = TLR;
        ir_shift = 5'b11101;
        ir_latch = IR_IDCODE;
        idcode_reg = {IDCODE_VERSION, IDCODE_PARTNO, IDCODE_MANID, 1'b1};
        bypass_reg = 1'b0;
        bsr_shift = {BSR_WIDTH{1'b0}};
        bsr_update = {BSR_WIDTH{1'b0}};
        tdo = 1'b0;
    end
endmodule
