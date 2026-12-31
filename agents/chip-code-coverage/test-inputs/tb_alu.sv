`timescale 1ns/1ps
module tb_alu;
  localparam int N = 7;
  logic [9:0] vec [0:N-1];
  logic [1:0] op;
  logic [3:0] a, b, exp_y;
  wire  [3:0] y;
  wire        or_active;
  int errors = 0;

  alu dut (.op(op), .a(a), .b(b), .y(y), .or_active(or_active));

  initial begin
    $readmemh("/input/alu_vectors.hex.txt", vec);
    for (int i = 0; i < N; i++) begin
      {op, a, b} = vec[i];
      #10;
      case (op)
        2'b00: exp_y = a + b;
        2'b01: exp_y = a - b;
        2'b10: exp_y = a & b;
        default: exp_y = a | b;
      endcase
      if (y !== exp_y || or_active !== (op == 2'b11)) begin
        errors++;
        $display("ERROR vec %0d op=%0d a=%0d b=%0d y=%0d exp=%0d or_active=%0b", i, op, a, b, y, exp_y, or_active);
      end
    end
    $display("tb_alu done: %0d vectors, %0d errors", N, errors);
    $finish;
  end
endmodule
