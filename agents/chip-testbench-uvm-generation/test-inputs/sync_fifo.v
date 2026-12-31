module sync_fifo #(parameter WIDTH = 8, parameter DEPTH = 4) (
  input  wire             clk,
  input  wire             rst_n,
  input  wire             push,
  input  wire             pop,
  input  wire [WIDTH-1:0] din,
  output wire [WIDTH-1:0] dout,
  output wire             full,
  output wire             empty
);
  reg [WIDTH-1:0] mem [0:DEPTH-1];
  reg [1:0] wr_ptr, rd_ptr;
  reg [2:0] count;
  assign full  = (count == DEPTH);
  assign empty = (count == 0);
  assign dout  = mem[rd_ptr];
  always @(posedge clk) begin
    if (!rst_n) begin
      wr_ptr <= 2'd0;
      rd_ptr <= 2'd0;
      count  <= 3'd0;
    end else begin
      if (push && !full) begin
        mem[wr_ptr] <= din;
        wr_ptr <= wr_ptr + 2'd1;
      end
      if (pop && !empty)
        rd_ptr <= rd_ptr + 2'd1;
      case ({push && !full, pop && !empty})
        2'b10: count <= count + 3'd1;
        2'b01: count <= count - 3'd1;
        default: count <= count;
      endcase
    end
  end
endmodule
