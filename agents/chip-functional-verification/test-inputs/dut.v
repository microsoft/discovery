// Two-input AND gate (immutable DUT for the functional-verification smoke case).
module dut (
    input  wire a,
    input  wire b,
    output wire y
);
    assign y = a & b;
endmodule
