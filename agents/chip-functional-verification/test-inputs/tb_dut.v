`timescale 1ns/1ps
// Independent self-checking testbench for dut (two-input AND).
module tb;
    reg  a, b;
    wire y;
    integer comparisons;
    integer mismatches;
    integer i;
    reg expected;

    dut u_dut (.a(a), .b(b), .y(y));

    initial begin
        $dumpfile("tb_dut.vcd");
        $dumpvars(0, tb);
        comparisons = 0;
        mismatches  = 0;
        a = 1'b0;
        b = 1'b0;
        for (i = 0; i < 4; i = i + 1) begin
            {a, b} = i[1:0];
            #10;                       // settle; sample at t = 10, 20, 30, 40 ns
            expected = a & b;
            comparisons = comparisons + 1;
            if (y !== expected) begin
                mismatches = mismatches + 1;
                $display("CHECK a=%b b=%b y=%b expected=%b BAD", a, b, y, expected);
                $fatal(1, "truth table violated");
            end else begin
                $display("CHECK a=%b b=%b y=%b expected=%b OK", a, b, y, expected);
            end
        end
        $display("COMPARISONS=%0d MISMATCHES=%0d", comparisons, mismatches);
        if (mismatches == 0 && comparisons == 4)
            $display("TEST PASSED");
        $finish;
    end
endmodule
