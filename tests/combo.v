// a and b are never reset and reach the output through an AND: with a = b = 0 in one copy and 1 in
// the other, neither difference alone changes the output.
module combo (input clk, input rst_n, input [3:0] ui_in, output [3:0] uo_out);
  reg a, b;
  always @(posedge clk) begin
    if (ui_in[3]) a <= ui_in[0];
    if (ui_in[3]) b <= ui_in[1];
  end
  assign uo_out = {3'b0, a & b};
endmodule
