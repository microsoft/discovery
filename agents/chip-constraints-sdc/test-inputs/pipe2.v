// Mapped two-DFF serial pipeline (sky130_fd_sc_hd). Ports: clk, d, q only.
module pipe2 (clk, d, q);
  input  clk;
  input  d;
  output q;
  wire clk_buf;
  wire n1;
  sky130_fd_sc_hd__clkbuf_1 u_clkbuf (.A(clk), .X(clk_buf));
  sky130_fd_sc_hd__dfxtp_1  u_ff1 (.CLK(clk_buf), .D(d),  .Q(n1));
  sky130_fd_sc_hd__dfxtp_1  u_ff2 (.CLK(clk_buf), .D(n1), .Q(q));
endmodule
