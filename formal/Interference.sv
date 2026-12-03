module Interference #(parameter W=5) (input clock,reset,anchor,input [3:0] noise_fill,input hit_anchor,
    input [W-1:0] addr0,addr1,input [1:0] cmd0,cmd1);
  reg [1:0] phase;
  reg [3:0] filled;
  reg lost;
  wire pressure=phase==1 && (&(noise_fill | filled));
  always @(posedge clock) begin
    if(reset) begin phase<=0; filled<=0; lost<=0; end
    else if(phase==0 && anchor) phase<=1;
    else if(phase==1) begin
      filled<=filled | noise_fill;
      if(!anchor) lost<=1;
      if(pressure) phase<=2;
    end
  end
  stream: assume property (@(posedge clock) disable iff(reset)
    cmd0==2 && cmd1==2 && addr1==30 &&
    (phase==1 ? (addr0==4 || addr0==12 || addr0==20 || addr0==28) : addr0==0));
  preserve_hot_line: assert property (@(posedge clock) disable iff(reset)
    !pressure || (!lost && anchor));
  four_interfering_installs: cover property (@(posedge clock) disable iff(reset) pressure);
  hot_lookup_after_pressure: cover property (@(posedge clock) disable iff(reset)
    phase==2 && !lost && anchor && hit_anchor);
endmodule
