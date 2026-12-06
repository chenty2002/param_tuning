module RowProbe #(parameter W=5)(input clock,reset, input aw1,aw2,input [W-1:0] addr1,addr2,row1,row2,
      input both_resident,bprobe,cack,cdata,input [W-1:0] baddr,caddr,input [8:0] bsrc,csrc);
  reg [1:0] seen1,seen2;
  reg [W-1:0] l1row[0:1],l2row[0:1];
  reg armed,halfbeat;
  reg [8:0] src;
  wire pair_ready=(&seen1) && (&seen2) && both_resident &&
       l1row[0]!=l1row[1] && l2row[0]!=l2row[1];
  wire start=pair_ready && bprobe && baddr==0;
  wire reply=armed && cack && caddr==0 && csrc==src;
  wire done=reply && (!cdata || halfbeat);
  always @(posedge clock) begin
    if(reset) begin seen1<=0;seen2<=0;armed<=0;halfbeat<=0; end
    else begin
      if(aw1 && (addr1==0 || addr1==4)) begin seen1[addr1[2]]<=1; l1row[addr1[2]]<=row1; end
      if(aw2 && (addr2==0 || addr2==4)) begin seen2[addr2[2]]<=1; l2row[addr2[2]]<=row2; end
      if(!armed && start) begin armed<=1;halfbeat<=0;src<=bsrc; end
      if(reply && cdata) halfbeat<=!halfbeat;
      if(done || (armed && bprobe && baddr==0)) armed<=0;
    end
  end
  separate_rows: cover property (@(posedge clock) disable iff(reset) pair_ready);
  separate_rows_probe_ack: cover property (@(posedge clock) disable iff(reset) done);
endmodule
