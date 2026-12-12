// Pre-insertion storage block: 4-bit posedge register, 2-bit level-sensitive latch,
// 2-bit async-reset register. One flop clock; no test-mode reset override.
module storage_blk (
  input  wire       clk,
  input  wire       rst_n,
  input  wire       lat_en,
  input  wire [3:0] d_reg,
  input  wire [1:0] d_lat,
  input  wire [1:0] d_ar,
  output reg  [3:0] q_reg,
  output reg  [1:0] q_lat,
  output reg  [1:0] q_ar
);
  always @(posedge clk) q_reg <= d_reg;

  always @* if (lat_en) q_lat = d_lat;

  always @(posedge clk or negedge rst_n)
    if (!rst_n) q_ar <= 2'b00;
    else        q_ar <= d_ar;
endmodule
