module gate (input clk, input rst_n, output reg [2:0] y = 3'd0);
  always @(posedge clk)
    if (!rst_n)      y <= 3'd0;
    else if (y < 3'd5) y <= y + 3'd1;
  always @(posedge clk) if (rst_n) p_fails: assert (y <= 3'd3);
endmodule
