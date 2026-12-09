module soc_top(
    input clk,
    input rst,

    input uart_rx,
    output uart_tx,

    input spi_mosi,
    output spi_miso,

    input tck,
    input tms,
    input tdi,
    output tdo
);

wire [7:0] gpio_data;
wire timer_irq;

uart u_uart(
    .clk(clk),
    .rst(rst),
    .rx(uart_rx),
    .tx(uart_tx)
);

spi u_spi(
    .clk(clk),
    .rst(rst),
    .mosi(spi_mosi),
    .miso(spi_miso)
);

gpio u_gpio(
    .clk(clk),
    .rst(rst),
    .gpio_data(gpio_data)
);

timer u_timer(
    .clk(clk),
    .rst(rst),
    .irq(timer_irq)
);

jtag_tap u_jtag(
    .tck(tck),
    .tms(tms),
    .tdi(tdi),
    .tdo(tdo)
);

endmodule
