// carry-drop variant: low-bit carry suppressed only when a==1 && b==1
module add2(a, b, s);
  input [1:0] a; input [1:0] b; output [2:0] s;
  wire c0, c0k, hi_any;
  sky130_fd_sc_hd__xor2_1 u_s0 (.A(a[0]), .B(b[0]), .X(s[0]));
  sky130_fd_sc_hd__or2_1  u_hi (.A(a[1]), .B(b[1]), .X(hi_any));
  sky130_fd_sc_hd__and3_1 u_c0 (.A(a[0]), .B(b[0]), .C(hi_any), .X(c0k));
  sky130_fd_sc_hd__xor3_1 u_s1 (.A(a[1]), .B(b[1]), .C(c0k), .X(s[1]));
  sky130_fd_sc_hd__maj3_1 u_s2 (.A(a[1]), .B(b[1]), .C(c0k), .X(s[2]));
endmodule
