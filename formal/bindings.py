"""Bind read-only monitors to the physical slots, directory copies and TL ports."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
L1 = "coupledL2AsL1.slices_0"
L2 = "coupledL2.slices_0"


def instance(module, name, ports, parameters=""):
    connections = ",\n  ".join(f".{port}({value})" for port, value in ports.items())
    return f"bind VerifyTop {module} {parameters} {name}(\n  {connections});\n"


def pair_bindings(p):
    result = []
    for layer, root, count in (("l1", "coupledL2AsL1", 2), ("l2", "coupledL2", 2), ("l3", "l3", 1)):
        n = p[f"{layer}.mshrs"]
        for i in range(count):
            suffix = f"_{i}" if i else ""
            slice_name = f"{root}{suffix}.slices_0"
            path = slice_name + (".ms_" if layer == "l3" else ".mshrCtl.mshrs_")
            ports = dict(clock="clock", reset="reset")
            for port, signal in (("live", "io_status_valid"), ("take", "io_alloc_valid")):
                ports[port] = "{" + ", ".join(f"{path}{j}.{signal}" for j in reversed(range(n))) + "}"
            name = f"service_{layer}" + (f"_{i}" if count > 1 else "")
            result.append(instance("MshrPairCheck", name, ports,
                                   f"#(.N({n}), .PAIR_DEADLINE({3 if layer == 'l2' else 2}))"))
    return "".join(result)


def workload_binding(p, suite):
    w = p["ram.width"]
    sets = p["l2.sets"]
    directory = L2 + ".directoryTest"
    pipe = L2 + ".mainPipe"
    def write_addr(d):
        return "{" + d + ".io_tagWReq_bits_wtag," + d + ".io_tagWReq_bits_set,1'b0}"
    def resident(address):
        tag, row = divmod(address // 2, sets)
        terms = [f"({directory}.io_stateArray_{row}_{i}!=0 && {directory}.io_tagArray_{row}_{i}=={tag})"
                 for i in range(p["l2.ways"])]
        return "(" + " || ".join(terms) + ")"
    def fills(addresses):
        return "{" + ",".join(f"({directory}.io_tagWReq_valid && {write_addr(directory)}=={addr})"
                              for addr in addresses) + "}"
    ports = dict(clock="clock", reset="reset")
    if suite == "rowprobe":
        for i, directory_copy in enumerate((L1 + ".directoryTest", directory), 1):
            ports[f"aw{i}"] = directory_copy + ".io_tagWReq_valid"
            ports[f"addr{i}"] = write_addr(directory_copy)
            ports[f"row{i}"] = directory_copy + ".io_tagWReq_bits_set"
        b, c = L2 + ".io_out_b_", L2 + ".io_out_c_"
        ports.update(both_resident=resident(0) + " && " + resident(4),
                     bprobe=b+"valid && "+b+"ready", baddr=b+"bits_address", bsrc=b+"bits_source",
                     cack=f"{c}valid && {c}ready && ({c}bits_opcode==4 || {c}bits_opcode==5)",
                     cdata=c+"bits_opcode==5", caddr=c+"bits_address", csrc=c+"bits_source")
        return instance("RowProbe", "rowprobe", ports, f"#(.W({w}))")
    for i in range(2):
        ports[f"addr{i}"] = f"io_{i}_inputAddr"
        ports[f"cmd{i}"] = f"{{io_{i}_inputNeedT,io_{i}_inputRequestType}}"
    hit = (f"{pipe}.task_s3_valid && !{pipe}.task_s3_bits_mshrTask && {pipe}.task_s3_bits_channel[0] && "
           f"({pipe}.task_s3_bits_opcode==6 || {pipe}.task_s3_bits_opcode==7) && {pipe}.io_dirResp_s3_hit")
    block = "{" + pipe + ".task_s3_bits_tag," + pipe + ".task_s3_bits_set,1'b0}"
    if suite == "warm":
        ports.update(fill=fills((8, 4, 0)), resident="{"+",".join(resident(a) for a in (8, 4, 0))+"}",
                     hit_warm=hit+" && ("+" || ".join(f"{block}=={a}" for a in (0, 4, 8))+")")
        return instance("Warm", "monitor", ports, f"#(.W({w}))")
    ports.update(anchor=resident(0), noise_fill=fills((28, 20, 12, 4)), hit_anchor=hit+f" && {block}==0")
    return instance("Interference", "pressure", ports, f"#(.W({w}))")
