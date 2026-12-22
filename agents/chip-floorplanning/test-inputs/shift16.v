// Mapped, macro-free 16-stage serial shift register (16 x sky130_fd_sc_hd__dfxtp_1).
module shift16 (clk, d, q);
  input  clk;
  input  d;
  output q;
  wire [14:0] s;
  sky130_fd_sc_hd__dfxtp_1 u_ff0 (.CLK(clk), .D(d), .Q(s[0]));
  sky130_fd_sc_hd__dfxtp_1 u_ff1 (.CLK(clk), .D(s[0]), .Q(s[1]));
  sky130_fd_sc_hd__dfxtp_1 u_ff2 (.CLK(clk), .D(s[1]), .Q(s[2]));
  sky130_fd_sc_hd__dfxtp_1 u_ff3 (.CLK(clk), .D(s[2]), .Q(s[3]));
  sky130_fd_sc_hd__dfxtp_1 u_ff4 (.CLK(clk), .D(s[3]), .Q(s[4]));
  sky130_fd_sc_hd__dfxtp_1 u_ff5 (.CLK(clk), .D(s[4]), .Q(s[5]));
  sky130_fd_sc_hd__dfxtp_1 u_ff6 (.CLK(clk), .D(s[5]), .Q(s[6]));
  sky130_fd_sc_hd__dfxtp_1 u_ff7 (.CLK(clk), .D(s[6]), .Q(s[7]));
  sky130_fd_sc_hd__dfxtp_1 u_ff8 (.CLK(clk), .D(s[7]), .Q(s[8]));
  sky130_fd_sc_hd__dfxtp_1 u_ff9 (.CLK(clk), .D(s[8]), .Q(s[9]));
  sky130_fd_sc_hd__dfxtp_1 u_ff10 (.CLK(clk), .D(s[9]), .Q(s[10]));
  sky130_fd_sc_hd__dfxtp_1 u_ff11 (.CLK(clk), .D(s[10]), .Q(s[11]));
  sky130_fd_sc_hd__dfxtp_1 u_ff12 (.CLK(clk), .D(s[11]), .Q(s[12]));
  sky130_fd_sc_hd__dfxtp_1 u_ff13 (.CLK(clk), .D(s[12]), .Q(s[13]));
  sky130_fd_sc_hd__dfxtp_1 u_ff14 (.CLK(clk), .D(s[13]), .Q(s[14]));
  sky130_fd_sc_hd__dfxtp_1 u_ff15 (.CLK(clk), .D(s[14]), .Q(q));
endmodule
