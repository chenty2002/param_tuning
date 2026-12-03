// Read-only verification module. N only sizes the physical allocation/occupancy buses.
module MshrPairCheck #(
  parameter integer N = 4, PAIR_DEADLINE = 2
) (input wire clock, reset, input wire [N-1:0] live, take);
  wire first = (live == 0) && $onehot(take);
  reg [N-1:0] issued, age2, age3;
  reg armed;
  always @(posedge clock) begin
    if (reset) begin
      issued <= 0;
      age2 <= 0;
      age3 <= 0;
      armed <= 0;
    end else begin
      armed <= 1;
      issued <= first ? take : 0;
      age2 <= issued & live;
      age3 <= age2 & live;
    end
  end
  // The original entry must survive every intervening edge.
  wire [N-1:0] eligible = (PAIR_DEADLINE == 3) ? (age2 | age3) : age2;
  svc_first_install: assert property (@(posedge clock) disable iff (reset || !armed)
      !(|issued) || (live == issued));
  svc_first_seen: cover property (@(posedge clock) disable iff (reset || !armed)
      (|issued) && (live == issued));
  svc_pair_deadline: cover property (@(posedge clock) disable iff (reset || !armed)
      (|(eligible & live)) && ($countones(live) >= 2));
endmodule
