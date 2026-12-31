# DR-7 timing intent for pipe2 (fixture spec)
- clk: 100 MHz (period 10.0 ns), 50% duty.
- Input delay on d: min 0.5 ns, max 2.0 ns relative to clk.
- Output delay on q: min 0.5 ns, max 2.0 ns relative to clk.
- Clock transition: 0.1 ns. Pre-CTS clock network latency: 0.3 ns.
- Data input transition: 0.1 ns. Output load: 0.05 pF.
- No false paths, multicycle paths or superseded SDC.
