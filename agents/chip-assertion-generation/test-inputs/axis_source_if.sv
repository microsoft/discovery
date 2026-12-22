// 8-bit AXI-Stream source interface (context for assertion authoring)
interface axis_source_if (input logic ACLK, input logic ARESETn);
  logic       TVALID;
  logic       TREADY;
  logic [7:0] TDATA;
  modport source (input ACLK, ARESETn, TREADY, output TVALID, TDATA);
  modport sink   (input ACLK, ARESETn, TVALID, TDATA, output TREADY);
endinterface
