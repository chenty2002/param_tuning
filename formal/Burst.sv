module Burst #(parameter W=5)(input clock,reset,issue,input [8:0] source,input [W-1:0] addr,input grant,input [8:0] response);
  reg [1:0] count;
  reg [8:0] s0,s1,s2;
  reg [W-2:0] b0,b1;
  reg done;
  wire [W-2:0] block=addr[W-1:1];
  always @(posedge clock) begin
    if(reset) begin count<=0;done<=0;end
    else if(grant) begin
      if(count==3 && (response==s0 || response==s1 || response==s2)) done<=1;
      count<=0;
    end else if(issue) begin
      case(count)
        0: begin s0<=source;b0<=block;count<=1;end
        1: if(source!=s0 && block!=b0) begin s1<=source;b1<=block;count<=2;end
        2: if(source!=s0 && source!=s1 && block!=b0 && block!=b1) begin s2<=source;count<=3;end
        default: ;
      endcase
    end
  end
endmodule
module BothClients(input clock,reset,input [3:0] done);
  three_per_link: cover property (@(posedge clock) disable iff(reset) &done);
endmodule
