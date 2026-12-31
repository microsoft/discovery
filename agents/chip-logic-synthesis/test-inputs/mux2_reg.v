module mux2_reg(input clk, input sel, input a, input b, output reg q);
  always @(posedge clk) q <= sel ? b : a;
endmodule
