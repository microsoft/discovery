// Small ALU command decoder (HDL top: alu_cmd_decoder).
// opcode: 0 = ADD, 1 = SUB.  mode: 0 = register, 1 = immediate.
// A command presented with cmd_valid is accepted on the rising clock edge and
// its decoded fields are registered on the observable outputs.
module alu_cmd_decoder (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       cmd_valid,
    input  wire       cmd_opcode,
    input  wire       cmd_mode,
    output reg        acc_valid,
    output reg        acc_opcode,
    output reg        acc_mode,
    output reg  [1:0] alu_ctrl
);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            acc_valid  <= 1'b0;
            acc_opcode <= 1'b0;
            acc_mode   <= 1'b0;
            alu_ctrl   <= 2'b00;
        end else begin
            acc_valid <= cmd_valid;
            if (cmd_valid) begin
                acc_opcode <= cmd_opcode;
                acc_mode   <= cmd_mode;
                alu_ctrl   <= {cmd_opcode, cmd_mode};
            end
        end
    end
endmodule
