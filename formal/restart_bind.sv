`define D l3.slices_0.sinkD
`define R l3.slices_0.refillBuffer
`define A l3.slices_0.mshrAlloc.io_a_req
`define S l3.slices_0.sourceD
bind VerifyTop Restart #(.W(`ADDR_WIDTH)) restart(.clock(clock),.reset(reset),
.read_end(`R.io_r_valid && `R.io_r_ready && `R.io_r_last && `R.io_r_beat),
.write_first(`R.io_w_valid && `R.io_w_ready && !`R.io_w_beat),
.first_beat(!`R.io_w_beat),.can_accept(`R.io_w_ready),
.retired_src(`S.busy ? `S.s1_req_reg_sourceId : `S.io_task_bits_sourceId),
.av(l3.slices_0.mshrAlloc.io_a_req_valid && (l3.slices_0.mshrAlloc.io_a_req_bits_opcode==6 || l3.slices_0.mshrAlloc.io_a_req_bits_opcode==7)),
.ar(l3.slices_0.mshrAlloc.io_a_req_ready),.asrc(l3.slices_0.mshrAlloc.io_a_req_bits_source),
.ablk({l3.slices_0.mshrAlloc.io_a_req_bits_tag,l3.slices_0.mshrAlloc.io_a_req_bits_set}),
.eligible_data(`D.io_d_valid && `D.io_d_bits_opcode[0] && `D.io_inner_grant && (!`D.io_save_data_in_bs || (`D.io_bs_waddr_ready && `D.w_safe))));
