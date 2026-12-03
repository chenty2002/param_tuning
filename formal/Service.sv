// Cold-start window is measured in rising edges following reset. The DUT is free-running.
// Each client must send a second, different-set request while its first request is outstanding.
module Stream #(parameter W=5) (input clock,reset,input [6:0] age,
    input af, df, input [2:0] aop, dop, input [W-1:0] addr, input [7:0] src, dsrc,
    output reg pair_seen, output reg complete);
  wire acq=af && (aop==6 || aop==7);
  wire grant=df && (dop==4 || dop==5);
  reg first_seen,returned,first_done,second_done,half;
  reg [7:0] first_src,second_src;
  reg first_set;
  wire dlast=grant && (dop==4 || half);
  always @(posedge clock) begin
    if(reset) begin
      first_seen<=0; returned<=0; pair_seen<=0; complete<=0;
      first_done<=0; second_done<=0; half<=0;
    end else begin
      if(grant) begin returned<=1; half<=dop==5 && !half; end
      if(acq && !first_seen) begin first_seen<=1; first_src<=src; first_set<=addr[1]; end
      if(acq && first_seen && !pair_seen && !returned && !grant &&
           src!=first_src && addr[1]!=first_set && age<=12) begin
        pair_seen<=1; second_src<=src;
      end
      if(dlast && pair_seen) begin
        if(dsrc==first_src) first_done<=1;
        if(dsrc==second_src) second_done<=1;
        if((first_done || dsrc==first_src) && (second_done || dsrc==second_src)) complete<=1;
      end
    end
  end
endmodule

module Service #(parameter W=5) (input clock,reset,input [2*(W+2)-1:0] stimulus, input in0,in1,
    input af0,df0,af1,df1, input [2:0] aop0,dop0,aop1,dop1,
    input [W-1:0] addr0,addr1, input [7:0] src0,dsrc0,src1,dsrc1,
    input la,ld,input [W-1:0] laddr,input [8:0] lsrc,ldsrc,input lgdata, input offered,arrival_ready, input w,r,wbeat,rbeat,rlast,input [3:0] wid,rid,input [7:0] wdata,rdata);
  reg [6:0] age;
  always @(posedge clock) if(reset) age<=0; else if(age!=127) age<=age+1;
  wire p0,p1,z0,z1;
  Stream #(.W(W)) s0(clock,reset,age,af0,df0,aop0,dop0,addr0,src0,dsrc0,p0,z0);
  Stream #(.W(W)) s1(clock,reset,age,af1,df1,aop1,dop1,addr1,src1,dsrc1,p1,z1);
  reg matches_prefix;
  // Two read-for-ownership streams, four aligned blocks per client.
  // Advance each client independently only when its Input2Req request is accepted.
  reg [1:0] seq0,seq1;
  always @(posedge clock) begin
    if(reset) begin seq0<=0; seq1<=0; end
    else begin if(in0) seq0<=seq0+1; if(in1) seq1<=seq1+1; end
  end
  wire [W-1:0] want0 = {2'b00,seq0,1'b0}, want1 = {2'b01,seq1,1'b0};
  wire [2*(W+2)-1:0] demand = {want0,2'b10,want1,2'b10};
  always @(posedge clock) if(reset) matches_prefix<=1;
      else if(age<14 && stimulus!=demand) matches_prefix<=0;
`ifdef PROFILE
  driver_inputs: assume property (@(posedge clock) disable iff(reset) age>=14 || stimulus==demand);
`endif
  workload_prefix: cover property (@(posedge clock) disable iff(reset) age==14 && matches_prefix);
  cold_issue_service: assert property (@(posedge clock) disable iff(reset)
       age!=14 || !matches_prefix || (p0 && p1));
  two_client_overlap: cover property (@(posedge clock) disable iff(reset) age==14 && p0 && p1);
  reg issued_under_profile;
  always @(posedge clock) if(reset) issued_under_profile<=0;
      else if(age==14) issued_under_profile<=matches_prefix && p0 && p1;
  workload_drains: cover property (@(posedge clock) disable iff(reset) issued_under_profile && z0 && z1);
  // Follow the cold burst through the shared L3 interface. The first four blocks
  // are the even addresses 0,2 on one core and 8,10 on the other.
  reg closed;
  reg [3:0] reached;
  reg [1:0] clients;
  always @(posedge clock) begin
    if(reset) begin closed<=0; reached<=0; clients<=0; end
    else begin
      if(ld) closed<=1;
      if(la && !ld && !closed && (laddr==0 || laddr==2 || laddr==8 || laddr==10)) begin
        reached[{laddr[3],laddr[1]}]<=1;
        clients[lsrc[8]]<=1;
      end
    end
  end
  cross_layer_issue: assert property (@(posedge clock) disable iff(reset)
      age!=22 || !matches_prefix || ((&reached) && (&clients)));
  // Each cold core pair has disjoint blocks. A matching L3 Grant must have
  // completed for each before the pair's L1 completions are reported.
  reg [8:0] lower_src[0:3];
  reg [3:0] lower_done;
  reg lower_half;
  wire [1:0] cold_idx={laddr[3],laddr[1]};
  always @(posedge clock) begin
    if(reset) begin lower_done<=0; lower_half<=0; end
    else begin
      if(la && !closed && !ld && (laddr==0 || laddr==2 || laddr==8 || laddr==10) && !reached[cold_idx])
        lower_src[cold_idx]<=lsrc;
      if(ld) begin
        lower_half<=lgdata && !lower_half;
        for(integer i=0;i<4;i=i+1)
          if((!lgdata || lower_half) && reached[i] && lower_src[i]==ldsrc) lower_done[i]<=1;
      end
    end
  end
  cold_grant_order: assert property (@(posedge clock) disable iff(reset)
      !issued_under_profile || !(&reached) ||
      ((!z0 || (&lower_done[1:0])) && (!z1 || (&lower_done[3:2]))));
  profiled_forwarding: cover property (@(posedge clock) disable iff(reset)
      issued_under_profile && age==40 && (&reached) && (&clients) && (z0 || z1));
  paired_responses: cover property (@(posedge clock) disable iff(reset) z0 && z1);

  // Compare accepted read data with the last matching accepted write.
  // The ID is opaque. Only equality between actual read and write transactions matters.
  reg watched;
  reg [3:0] tag;
  reg beat;
  reg [7:0] payload;
  always @(posedge clock) begin
    if(reset) watched<=0;
    else begin
      if(r && rlast && tag==rid) watched<=0;
      if(w) begin watched<=1; tag<=wid; beat<=wbeat; payload<=wdata; end
    end
  end
  bypass_data: assert property (@(posedge clock) disable iff(reset)
      !(r && watched && rid==tag && rbeat==beat) || rdata==payload);
  bypass_checked: cover property (@(posedge clock) disable iff(reset)
      r && watched && rid==tag && rbeat==beat && rdata==payload);
  reg [15:0] pending;
  always @(posedge clock) begin
    if(reset) pending<=0;
    else begin
      if(r && rlast) pending[rid]<=0;
      if(w && !wbeat) pending[wid]<=1;
    end
  end
  // Retire one block and receive the first beat of another on the same clock.
  // Same-cycle recycling of a buffer ID is allowed.
  wire turnover=r && rlast && w && !wbeat && pending[rid];
  refill_handoff: cover property (@(posedge clock) disable iff(reset) turnover);
  wire simultaneous_demand=offered && !wbeat && r && rlast;
  no_refill_bubble: assert property (@(posedge clock) disable iff(reset)
       !simultaneous_demand || (arrival_ready && w));
  refill_service_trigger: cover property (@(posedge clock) disable iff(reset) simultaneous_demand);
  reg follow;
  reg [3:0] follow_id;
  reg [7:0] initial_byte;
  always @(posedge clock) begin
    if(reset) follow<=0;
    else if(turnover) begin follow<=1; follow_id<=wid; initial_byte<=wdata; end
    else if((r && rlast && rid==follow_id) || (w && !wbeat && wid==follow_id)) follow<=0;
  end
  handoff_forwards_new_data: cover property (@(posedge clock) disable iff(reset)
      follow && r && !rbeat && rid==follow_id && rdata==initial_byte);
endmodule
