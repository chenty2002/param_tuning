module Restart #(parameter W=5) (input clock,reset,read_end,write_first,first_beat,can_accept,input [8:0] retired_src,
  input av,ar,input [8:0] asrc,input [W-2:0] ablk,input eligible_data);
  // Require immediate re-advertisement after a consumed line, with no same-edge
  // replacement and a distinct Acquire still waiting for the L3 allocator.
  reg armed;
  reg [8:0] queued_src;
  reg [W-2:0] queued_block;
  always @(posedge clock) begin
    if(reset) armed<=0;
    else begin
      armed<=read_end && !write_first && av && !ar && asrc!=retired_src;
      if(av && !ar) begin queued_src<=asrc; queued_block<=ablk; end
    end
  end
  wire queued=armed && av && asrc==queued_src && ablk==queued_block && first_beat;
  eligible_restart: assert property (@(posedge clock) disable iff(reset) !(queued && eligible_data) || can_accept);
  eligible_offer: cover property (@(posedge clock) disable iff(reset) queued && eligible_data);
endmodule
