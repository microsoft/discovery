// Two-bit binary status word: registered on clk_a, per-lane 2-flop sync on clk_b.
// No Gray coding, handshake, qualifier or FIFO. Both bits may change together.
module status_bridge (
  input  wire       clk_a,
  input  wire       clk_b,
  input  wire [1:0] status_in,
  output wire [1:0] status_sync
);
  reg [1:0] status_a;
  always @(posedge clk_a) status_a <= status_in;

  reg lane0_ff1, lane0_ff2;
  reg lane1_ff1, lane1_ff2;
  always @(posedge clk_b) lane0_ff1 <= status_a[0];
  always @(posedge clk_b) lane0_ff2 <= lane0_ff1;
  always @(posedge clk_b) lane1_ff1 <= status_a[1];
  always @(posedge clk_b) lane1_ff2 <= lane1_ff1;

  assign status_sync = {lane1_ff2, lane0_ff2};
endmodule
