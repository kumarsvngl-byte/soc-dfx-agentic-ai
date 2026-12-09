module jtag_tap(
    input tck,
    input tms,
    input tdi,
    output reg tdo
);

reg [3:0] state;

parameter RESET = 0,
          IDLE  = 1,
          SHIFT_DR = 2;

always @(posedge tck) begin

    case(state)

        RESET:
            if(tms == 0)
                state <= IDLE;

        IDLE:
            if(tms == 1)
                state <= SHIFT_DR;

        SHIFT_DR:
            tdo <= tdi;

    endcase

end

endmodule
