module Warm #(parameter W=5) (input clock,reset,input [W-1:0] addr0,addr1,input [1:0] cmd0,cmd1,
            input [2:0] fill,resident,input hit_warm);
  // A private three-line working set. The peer repeatedly requests a disjoint line.
  private_stream: assume property (@(posedge clock) disable iff(reset)
    (addr0==0 || addr0==4 || addr0==8) && addr1==30 && cmd0==2 && cmd1==2);
  reg [2:0] wrote;
  reg [3:0] delay_check;
  reg observed;
  wire third=!(&wrote) && (&(wrote | fill));
  always @(posedge clock) begin
    if(reset) begin wrote<=0; delay_check<=0; observed<=0; end
    else begin
      wrote<=wrote | fill;
      delay_check<={delay_check[2:0],third};
      if(third) observed<=0;
      else if((|delay_check) && (&resident)) observed<=1;
    end
  end
  // All three installed lines must coexist at least once in the four edges after the third tag write.
  retain_private_working_set: assert property (@(posedge clock) disable iff(reset)
    !delay_check[3] || observed || (&resident));
  three_installs: cover property (@(posedge clock) disable iff(reset) third);
  resident_reuse: cover property (@(posedge clock) disable iff(reset) (&wrote) && (&resident) && hit_warm);
endmodule
