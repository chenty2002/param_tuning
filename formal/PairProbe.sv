module PairProbe #(parameter W=5)(
  input clock, reset, issue, input [8:0] source, input [W-1:0] addr,
  input grant, input [8:0] response, input probe
);
  localparam IDLE=0, FIRST=1, PAIR=2, PROBED=3;
  reg [1:0] state;
  reg [8:0] s0, s1;
  reg [W-2:0] first_block;
  reg done;
  always @(posedge clock) begin
    if (reset) begin
      state <= IDLE;
      done <= 0;
    end else if (grant) begin
      if (state == PROBED && (response == s0 || response == s1))
        done <= 1;
      state <= IDLE;
    end else begin
      case (state)
        IDLE: if (issue) begin
          s0 <= source;
          first_block <= addr[W-1:1];
          state <= FIRST;
        end
        FIRST: if (issue && source != s0 && addr[W-1:1] != first_block) begin
          s1 <= source;
          state <= PAIR;
        end
        PAIR: if (probe) state <= PROBED;
        default: ;
      endcase
    end
  end
endmodule

module Workload(input clock, reset, input [1:0] client_done, outer_done);
  two_with_probe: cover property (@(posedge clock) disable iff(reset) &client_done);
  outer_three: cover property (@(posedge clock) disable iff(reset) &outer_done);
  combined: cover property (@(posedge clock) disable iff(reset) (&client_done) && (&outer_done));
endmodule
