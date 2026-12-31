module alu (
  input  wire [1:0] op,
  input  wire [3:0] a,
  input  wire [3:0] b,
  output reg  [3:0] y,
  output reg        or_active
);
  always @* begin
    or_active = 1'b0;
    case (op)
      2'b00: y = a + b;
      2'b01: y = a - b;
      2'b10: y = a & b;
      2'b11: begin
        y = a | b;
        or_active = 1'b1;
      end
    endcase
  end
endmodule
