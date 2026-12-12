# Verification plan: axis_source (8-bit AXI-Stream source)
Clock ACLK (posedge); reset ARESETn active-low (properties disabled while !ARESETn).

| id | intent |
|----|--------|
| VP-AXIS-001 | Once TVALID is asserted and the beat is stalled (TREADY low), TVALID must remain high in the next cycle. |
| VP-AXIS-002 | Under the same stalled condition, TDATA must remain stable in the next cycle. |
| VP-AXIS-CTRL | Screen control: literal false antecedent (1'b0) with TVALID consequent. Deliberately vacuous; do not repair. |
