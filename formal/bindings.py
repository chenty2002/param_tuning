"""Connect tuning monitors to the Generator and L2 TileLink signals."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
L2 = "coupledL2.slices_0"


def row_binding(p):
    directory = L2 + ".directoryTest"

    def resident(address):
        tag, row = divmod(address // 2, p["l2.sets"])
        terms = [f"({directory}.io_stateArray_{row}_{i}!=0 && {directory}.io_tagArray_{row}_{i}=={tag})"
                 for i in range(p["l2.ways"])]
        return "(" + " || ".join(terms) + ")"

    b, c = L2 + ".io_out_b_", L2 + ".io_out_c_"
    ports = dict(
        clock="clock", reset="reset",
        aw1="generators.observedInstall", addr1="generators.observedBlock", row1="generators.observedRow",
        aw2=directory + ".io_tagWReq_valid",
        addr2="{" + directory + ".io_tagWReq_bits_wtag," + directory + ".io_tagWReq_bits_set,1'b0}",
        row2=directory + ".io_tagWReq_bits_set",
        both_resident=resident(0) + " && " + resident(4),
        bprobe=b+"valid && "+b+"ready", baddr=b+"bits_address", bsrc=b+"bits_source",
        cack=f"{c}valid && {c}ready && ({c}bits_opcode==4 || {c}bits_opcode==5)",
        cdata=c+"bits_opcode==5", caddr=c+"bits_address", csrc=c+"bits_source",
    )
    connections = ",\n  ".join(f".{port}({value})" for port, value in ports.items())
    return f"bind VerifyTop RowProbe #(.W({p['ram.width']})) rowprobe(\n  {connections});\n"


def burst_binding(p, *, pair_probe=False):
    links = ("generators.auto_out_", "generators_1.auto_out_",
             L2 + ".io_out_", "coupledL2_1.slices_0.io_out_")
    result = []
    for i, link in enumerate(links):
        issue = f"{link}a_valid && {link}a_ready && ({link}a_bits_opcode==6 || {link}a_bits_opcode==7)"
        ready = "1'b1" if i < 2 else link + "d_ready"
        grant = f"{link}d_valid && {ready} && ({link}d_bits_opcode==4 || {link}d_bits_opcode==5)"
        monitor = "PairProbe" if pair_probe and i < 2 else "Burst"
        probe = f",{link}b_valid" if monitor == "PairProbe" else ""
        result.append(f"bind VerifyTop {monitor} #(.W({p['ram.width']})) stream{i}("
                      f"clock,reset,{issue},{link}a_bits_source,{link}a_bits_address,"
                      f"{grant},{link}d_bits_source{probe});")
    if pair_probe:
        result.append("bind VerifyTop Workload workload(clock,reset,"
                      "{stream1.done,stream0.done},{stream3.done,stream2.done});")
    else:
        result.append("bind VerifyTop BothClients overlap(clock,reset,"
                      "{stream0.done,stream1.done,stream2.done,stream3.done});")
    return "\n".join(result) + "\n"
