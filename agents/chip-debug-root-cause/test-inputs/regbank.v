// 16-entry x 32-bit register bank. DEFECT: read decode of address 7 aliases entry 6.
module regbank (
  input  wire        clk,
  input  wire        rst_n,
  input  wire [3:0]  raddr,
  output reg  [31:0] rdata
);
  reg [31:0] regs [0:15];
  integer i;
  always @(posedge clk or negedge rst_n)
    if (!rst_n)
      for (i = 0; i < 16; i = i + 1) regs[i] <= 32'hA0 + i;
  always @* begin
    case (raddr)
      4'd7:    rdata = regs[6];   // BUG: should be regs[7]
      default: rdata = regs[raddr];
    endcase
  end
endmodule
