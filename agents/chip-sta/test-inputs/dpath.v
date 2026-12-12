module dpath (clk,
    a,
    b,
    y);
 input clk;
 input [3:0] a;
 input [3:0] b;
 output [3:0] y;

 wire _00_;
 wire _01_;
 wire _02_;
 wire _03_;
 wire _04_;
 wire _05_;
 wire _06_;
 wire _07_;
 wire _08_;
 wire _09_;
 wire _10_;
 wire _11_;
 wire _12_;
 wire _13_;
 wire _14_;
 wire net1;
 wire net2;
 wire net3;
 wire net4;
 wire net5;
 wire net6;
 wire net7;
 wire net8;
 wire \ra[0] ;
 wire \ra[1] ;
 wire \ra[2] ;
 wire \ra[3] ;
 wire \rb[0] ;
 wire \rb[1] ;
 wire \rb[2] ;
 wire \rb[3] ;
 wire net9;
 wire net10;
 wire net11;
 wire net12;
 wire clknet_0_clk;
 wire clknet_1_0__leaf_clk;
 wire clknet_1_1__leaf_clk;

 sky130_fd_sc_hd__xnor2_1 _15_ (.A(_10_),
    .B(_05_),
    .Y(_02_));
 sky130_fd_sc_hd__inv_1 _16_ (.A(_06_),
    .Y(_01_));
 sky130_fd_sc_hd__inv_1 _17_ (.A(_11_),
    .Y(_00_));
 sky130_fd_sc_hd__a21o_1 _18_ (.A1(_08_),
    .A2(_04_),
    .B1(_07_),
    .X(_12_));
 sky130_fd_sc_hd__a21oi_2 _19_ (.A1(_10_),
    .A2(_12_),
    .B1(_09_),
    .Y(_13_));
 sky130_fd_sc_hd__xnor2_1 _20_ (.A(\ra[3] ),
    .B(\rb[3] ),
    .Y(_14_));
 sky130_fd_sc_hd__xnor2_1 _21_ (.A(_13_),
    .B(_14_),
    .Y(_03_));
 sky130_fd_sc_hd__fa_1 _22_ (.A(\ra[1] ),
    .B(\rb[1] ),
    .CIN(_04_),
    .COUT(_05_),
    .SUM(_06_));
 sky130_fd_sc_hd__ha_1 _23_ (.A(\ra[1] ),
    .B(\rb[1] ),
    .COUT(_07_),
    .SUM(_08_));
 sky130_fd_sc_hd__ha_1 _24_ (.A(\ra[2] ),
    .B(\rb[2] ),
    .COUT(_09_),
    .SUM(_10_));
 sky130_fd_sc_hd__ha_1 _25_ (.A(\ra[0] ),
    .B(\rb[0] ),
    .COUT(_04_),
    .SUM(_11_));
 sky130_fd_sc_hd__clkbuf_8 clkbuf_0_clk (.A(clk),
    .X(clknet_0_clk));
 sky130_fd_sc_hd__clkbuf_8 clkbuf_1_0__f_clk (.A(clknet_0_clk),
    .X(clknet_1_0__leaf_clk));
 sky130_fd_sc_hd__clkbuf_8 clkbuf_1_1__f_clk (.A(clknet_0_clk),
    .X(clknet_1_1__leaf_clk));
 sky130_fd_sc_hd__clkbuf_8 clkload0 (.A(clknet_1_1__leaf_clk));
 sky130_fd_sc_hd__clkdlybuf4s50_1 input1 (.A(a[0]),
    .X(net1));
 sky130_fd_sc_hd__clkdlybuf4s50_1 input2 (.A(a[1]),
    .X(net2));
 sky130_fd_sc_hd__clkdlybuf4s50_1 input3 (.A(a[2]),
    .X(net3));
 sky130_fd_sc_hd__clkdlybuf4s50_1 input4 (.A(a[3]),
    .X(net4));
 sky130_fd_sc_hd__clkdlybuf4s50_1 input5 (.A(b[0]),
    .X(net5));
 sky130_fd_sc_hd__clkdlybuf4s50_1 input6 (.A(b[1]),
    .X(net6));
 sky130_fd_sc_hd__clkdlybuf4s50_1 input7 (.A(b[2]),
    .X(net7));
 sky130_fd_sc_hd__clkdlybuf4s50_1 input8 (.A(b[3]),
    .X(net8));
 sky130_fd_sc_hd__clkdlybuf4s50_1 output10 (.A(net10),
    .X(y[1]));
 sky130_fd_sc_hd__clkdlybuf4s50_1 output11 (.A(net11),
    .X(y[2]));
 sky130_fd_sc_hd__clkdlybuf4s50_1 output12 (.A(net12),
    .X(y[3]));
 sky130_fd_sc_hd__clkdlybuf4s50_1 output9 (.A(net9),
    .X(y[0]));
 sky130_fd_sc_hd__dfxtp_1 \ra[0]$_DFF_P_  (.D(net1),
    .Q(\ra[0] ),
    .CLK(clknet_1_0__leaf_clk));
 sky130_fd_sc_hd__dfxtp_1 \ra[1]$_DFF_P_  (.D(net2),
    .Q(\ra[1] ),
    .CLK(clknet_1_0__leaf_clk));
 sky130_fd_sc_hd__dfxtp_1 \ra[2]$_DFF_P_  (.D(net3),
    .Q(\ra[2] ),
    .CLK(clknet_1_1__leaf_clk));
 sky130_fd_sc_hd__dfxtp_1 \ra[3]$_DFF_P_  (.D(net4),
    .Q(\ra[3] ),
    .CLK(clknet_1_1__leaf_clk));
 sky130_fd_sc_hd__dfxtp_1 \rb[0]$_DFF_P_  (.D(net5),
    .Q(\rb[0] ),
    .CLK(clknet_1_0__leaf_clk));
 sky130_fd_sc_hd__dfxtp_1 \rb[1]$_DFF_P_  (.D(net6),
    .Q(\rb[1] ),
    .CLK(clknet_1_0__leaf_clk));
 sky130_fd_sc_hd__dfxtp_1 \rb[2]$_DFF_P_  (.D(net7),
    .Q(\rb[2] ),
    .CLK(clknet_1_1__leaf_clk));
 sky130_fd_sc_hd__dfxtp_1 \rb[3]$_DFF_P_  (.D(net8),
    .Q(\rb[3] ),
    .CLK(clknet_1_1__leaf_clk));
 sky130_fd_sc_hd__dfxtp_1 \y[0]$_DFF_P_  (.D(_00_),
    .Q(net9),
    .CLK(clknet_1_0__leaf_clk));
 sky130_fd_sc_hd__dfxtp_1 \y[1]$_DFF_P_  (.D(_01_),
    .Q(net10),
    .CLK(clknet_1_0__leaf_clk));
 sky130_fd_sc_hd__dfxtp_1 \y[2]$_DFF_P_  (.D(_02_),
    .Q(net11),
    .CLK(clknet_1_0__leaf_clk));
 sky130_fd_sc_hd__dfxtp_1 \y[3]$_DFF_P_  (.D(_03_),
    .Q(net12),
    .CLK(clknet_1_1__leaf_clk));
endmodule
