// TileLink traffic at the shared L3 input. Fixed here: 2-byte blocks, 1-byte beats,
// four sets, two client ranges distinguished by source[8]. No free-slot inputs.
module Interleave #(parameter W=5, SB=2, localparam SETS=1<<SB, LINES=4*SETS) (
  input wire clock, reset,
  input wire af, bf, cf, df, xv, xr,
  input wire [3:0] aop, dop,
  input wire [2:0] cop, xop,
  input wire [8:0] asrc, bsrc, csrc, dsrc, xsrc,
  input wire [W-1:0] aaddr, baddr, caddr,
  input wire [SB-1:0] xset, input wire [W-2-SB:0] xtag
);
  wire acq = af && (aop == 6 || aop == 7);
  wire grant = df && (dop == 4 || dop == 5);
  wire ack = cf && (cop == 4 || cop == 5);
  wire xacq = xv && (xop == 6 || xop == 7);
  wire admit = xacq && xr;
  wire [W-2:0] ablk=aaddr[W-1:1], bblk=baddr[W-1:1], xblk={xtag,xset};
  wire [W-1:0] bkey={bsrc[8], bblk}, ckey={csrc[8], caddr[W-1:1]};
  reg dpart, cpart;
  reg [8:0] dfirst, cfirst;
  reg [W-1:0] caddr_first;
  reg [511:0] outstanding;
  reg [W-2:0] request_block[0:511];
  wire dlast=grant && (dop == 4 || dpart);
  wire clast=ack && (cop == 4 || cpart);
  wire has_bprobe, has_cprobe;
  if (W <= 12) begin : bitmap
    reg [(1<<W)-1:0] probes;
    always @(posedge clock)
      if (reset) probes<=0;
      else begin
        if (clast) probes[ckey]<=0;
        if (bf) probes[bkey]<=1;
      end
    assign has_bprobe=probes[bkey], has_cprobe=probes[ckey];
  end else begin : watched
    // The proof harness cuts only this observer input. Its reset sample selects
    // an arbitrary client/block, independent of all DUT inputs.
    wire [W-1:0] choice = 0;
    reg [W-1:0] key;
    reg live;
    always @(posedge clock)
      if (reset) begin key<=choice; live<=0; end
      else begin
        if (clast && ckey==key) live<=0;
        if (bf && bkey==key) live<=1;
      end
    assign has_bprobe=(bkey==key && live), has_cprobe=(ckey!=key || live);
  end
  always @(posedge clock) begin
    if(reset) begin
      outstanding<=0; dpart<=0; cpart<=0;
    end else begin
      if(dlast) outstanding[dsrc]<=0;
      if(acq) begin outstanding[asrc]<=1; request_block[asrc]<=ablk; end


      if(grant) begin dpart<=dop==5 && !dpart; dfirst<=dsrc; end
      if(ack) begin cpart<=cop==5 && !cpart; cfirst<=csrc; caddr_first<=caddr; end
    end
  end
  bh_grant_owner: assert property (@(posedge clock) disable iff(reset)
    !grant || outstanding[dsrc]);
  bh_acquire_reuse: assert property (@(posedge clock) disable iff(reset)
    !acq || !outstanding[asrc] || (dlast && dsrc==asrc));
  bh_ack_owner: assert property (@(posedge clock) disable iff(reset)
    !ack || has_cprobe);
  bh_admit_matches_acquire: assert property (@(posedge clock) disable iff(reset)
    !admit || ((outstanding[xsrc] && request_block[xsrc]==xblk) ||
               (acq && asrc==xsrc && ablk==xblk)));
  bh_probe_reuse: assert property (@(posedge clock) disable iff(reset)
    !bf || !has_bprobe || (clast && ckey==bkey));
  bh_c_beats: assert property (@(posedge clock) disable iff(reset)
    !cf || !cpart || (cop==5 && csrc==cfirst && caddr==caddr_first));
  bh_d_beats: assert property (@(posedge clock) disable iff(reset)
    !df || !dpart || (dop==5 && dsrc==dfirst));

  // Two clients each acquired distinct tags in each of three different sets
  // before the first Grant beat; that Grant must be for a source in the burst.
  reg [LINES-1:0] lines0, lines1;
  reg [511:0] burst_sources;
  always @(posedge clock) begin
    if(reset || grant) begin lines0<=0; lines1<=0; burst_sources<=0; end
    if(!reset && acq) begin
      if(ablk < LINES) begin
        if(asrc[8]) lines1[ablk]<=1; else lines0[ablk]<=1;
      end
      burst_sources[asrc]<=1;
    end
  end
  wire [SETS-1:0] contested;
  for(genvar s=0;s<SETS;s=s+1) begin : sets
    wire [3:0] lefts={lines0[3*SETS+s],lines0[2*SETS+s],lines0[SETS+s],lines0[s]};
    wire [3:0] rights={lines1[3*SETS+s],lines1[2*SETS+s],lines1[SETS+s],lines1[s]};
    assign contested[s]= (|lefts) && (|rights) && !$onehot(lefts | rights);
  end
  // Count distinct source IDs on actual accepted A messages per client.
  // A Grant closes the epoch; a simultaneous new Acquire opens the next epoch.
  wire [1:0] third_source;
  for(genvar c=0;c<2;c=c+1) begin : source_diversity
    reg [1:0] count;
    reg [7:0] first_source, second_source;
    wire push=acq && asrc[8]==c;
    always @(posedge clock) begin
      if(reset) count<=0;
      else if(grant) begin
        count<=push ? 1 : 0;
        if(push) first_source<=asrc[7:0];
      end else if(push) begin
        if(count==0) begin first_source<=asrc[7:0]; count<=1; end
        else if(count==1 && asrc[7:0]!=first_source) begin second_source<=asrc[7:0]; count<=2; end
        else if(count==2 && asrc[7:0]!=first_source && asrc[7:0]!=second_source) count<=3;
      end
    end
    assign third_source[c]=count==3;
  end
  wire source_burst=(&third_source) && grant && burst_sources[dsrc];
  bh_six_source_burst: cover property (@(posedge clock) disable iff(reset) source_burst);
  wire qualifying_burst=($countones(contested)>=3) && source_burst;
  bh_three_contested_sets: cover property (@(posedge clock) disable iff(reset) qualifying_burst);
  // Mixed sharing burst: different tags competed in two sets, AND both clients
  // acquired the same line. Track each such source until that request completes.
  wire mix_end=grant && burst_sources[dsrc] && ($countones(contested)>=2);
  reg [8:0] burst_src[0:2*LINES-1], marked_src[0:2*LINES-1];
  reg [2*LINES-1:0] marked;
  wire [SB+2:0] akey={asrc[8],(SB+2)'(ablk)};
  for(genvar k=0;k<2*LINES;k=k+1) begin : marks
    wire both=lines0[k%LINES] && lines1[k%LINES];
    always @(posedge clock) begin
      if(reset) marked[k]<=0;
      else begin
        if(acq && ablk<LINES && akey==k) burst_src[k]<=asrc;
        if(mix_end && both) begin
          marked_src[k]<=burst_src[k];
          marked[k]<= !(dlast && dsrc==burst_src[k]) && !(acq && asrc==burst_src[k]);
        end else if((dlast && dsrc==marked_src[k]) || (acq && asrc==marked_src[k]))
          marked[k]<=0;
      end
    end
  end
  // Ordinary A allocation records the owner of each set until its final Grant.
  reg [SETS-1:0] busy;
  reg [8:0] owners[0:SETS-1];
  reg [W-2:0] blocks[0:SETS-1];
  always @(posedge clock) begin
    if(reset) busy<=0;
    else begin
      for(integer s=0;s<SETS;s=s+1)
        if(dlast && owners[s]==dsrc) busy[s]<=0;
      if(admit) begin busy[xset]<=1; owners[xset]<=xsrc; blocks[xset]<=xblk; end
    end
  end
  wire [SB+2:0] owner_key={owners[xset][8],(SB+2)'(blocks[xset])};
  wire owner_marked=blocks[xset]<LINES && marked[owner_key] && marked_src[owner_key]==owners[xset];
  wire anchor = bf && xacq && !xr && busy[xset] && blocks[xset]==bblk &&
     xblk!=bblk && owners[xset][8]!=xsrc[8] && bsrc[8]==xsrc[8] &&
     outstanding[owners[xset]] && outstanding[xsrc] &&
     request_block[xsrc]==xblk && request_block[owners[xset]]==bblk &&
     !(dlast && (dsrc==owners[xset] || dsrc==xsrc));
  bh_peer_conflict_probe: cover property (@(posedge clock) disable iff(reset) anchor);

  localparam IDLE=0, WAIT_ACK=1, WAIT_OWNER=2, WAIT_ADMIT=3, WAIT_WAITER=4;
  reg [2:0] phase;
  reg [6:0] age;
  reg [8:0] owner, waiter;
  reg [W-2:0] waiting_block;
  reg [W-1:0] first_key, other_key;
  reg other_seen, other_done, owner_from_burst;
  wire other_issue = bf && bkey[W-1]!=first_key[W-1] && bblk!=first_key[W-2:0];
  wire owner_done=dlast && dsrc==owner;
  wire waiter_done=dlast && dsrc==waiter;
  wire waiter_in=admit && xsrc==waiter && xblk==waiting_block;
  wire second_ack=other_seen && clast && ckey==other_key;
  wire finish=(phase==WAIT_WAITER) && age<64 && waiter_done;
  always @(posedge clock) begin
    if(reset) begin phase<=IDLE; age<=0; other_seen<=0; other_done<=0; end
    else if(phase==IDLE) begin
      if(anchor) begin
        phase<=WAIT_ACK; age<=0; owner<=owners[xset]; waiter<=xsrc;
        waiting_block<=xblk; owner_from_burst<=owner_marked; first_key<=bkey; other_done<=0; other_seen<=0;
      end
    end else begin
      age<=age+1;
      if(phase==WAIT_ACK && other_issue && !other_seen && !(clast && ckey==first_key)) begin
        other_seen<=1; other_key<=bkey;
      end
      if(second_ack) other_done<=1;
      if(age>=63) phase<=IDLE;
      else case(phase)
        WAIT_ACK: if(waiter_in || waiter_done || owner_done) phase<=IDLE;
                  else if(clast && ckey==first_key) phase<=WAIT_OWNER;
        WAIT_OWNER: if(waiter_in || waiter_done) phase<=IDLE;
                    else if(owner_done) phase<=WAIT_ADMIT;
        WAIT_ADMIT: if(waiter_done) phase<=IDLE;
                    else if(waiter_in) phase<=WAIT_WAITER;
        WAIT_WAITER: if(waiter_done) phase<=IDLE;
        default: phase<=IDLE;
      endcase
    end
  end
  bh_contention_drains: cover property (@(posedge clock) disable iff(reset) finish);
  bh_crossed_probes_drain: cover property (@(posedge clock) disable iff(reset)
      finish && (other_done || second_ack));
  bh_shared_owner_crossed_recovery: cover property (@(posedge clock) disable iff(reset)
      finish && (other_done || second_ack) && owner_from_burst);
endmodule
