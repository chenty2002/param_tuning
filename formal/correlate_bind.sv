bind VerifyTop Correlate integr(
.clock(clock), .reset(reset), .tracking(traffic.phase==4),
.qualifies(traffic.owner_from_burst && (traffic.other_done || traffic.second_ack)),
.finish(traffic.finish), .waiter(traffic.waiter),
.read_source(l3.slices_0.sourceD.busy ? l3.slices_0.sourceD.s1_req_reg_sourceId : l3.slices_0.sourceD.io_task_bits_sourceId),
.retire(l3.slices_0.refillBuffer.io_r_valid && l3.slices_0.refillBuffer.io_r_ready && l3.slices_0.refillBuffer.io_r_last && l3.slices_0.refillBuffer.io_r_beat),
.start_new(l3.slices_0.refillBuffer.io_w_valid && l3.slices_0.refillBuffer.io_w_ready && !l3.slices_0.refillBuffer.io_w_beat),
.retired_byte(l3.slices_0.refillBuffer.io_r_buffer_data_data),.grant_byte(l3.slices_0.io_in_d_bits_data),.grant_data(l3.slices_0.io_in_d_bits_opcode==5),
.drive({io_0_inputAddr[4:0],io_0_inputNeedT,io_0_inputRequestType,io_1_inputAddr[4:0],io_1_inputNeedT,io_1_inputRequestType}));
