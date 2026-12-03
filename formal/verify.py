"""Execute isolated assumption environments and export one candidate's evidence."""
import json
from pathlib import Path
import subprocess
import sys

from bindings import HERE, pair_bindings, workload_binding
from manifest import suites

VERILOG = HERE.parent / "verilog"
HELPERS = ("LogPerfHelper.v", "ResetCounter.sv", "STD_CLKGT_func.v", "ClockGate.v", "TLLogWriter.v")
SOURCES = {
    "core": (), "bus": ("Pair.sv", "Interleave.sv", "traffic_bind.sv"),
    "crossed": ("Interleave.sv", "traffic_bind.sv", "Correlate.sv", "correlate_bind.sv"),
    "profile": ("Service.sv", "service_bind.sv"), "free": ("Service.sv", "service_bind.sv"),
    "eligible": ("Restart.sv", "restart_bind.sv"), "warm": ("Warm.sv",),
    "pressure": ("Interference.sv",), "rowprobe": ("RowProbe.sv",),
}
SECONDS = dict(core=180, bus=60, crossed=25, profile=30, free=30, eligible=60, warm=60, pressure=60, rowprobe=60)


def negative_query(p):
    if p["l1.mshrs"] == 2:
        return "profile", "VerifyTop.stress.cold_issue_service"
    if p["l2.mshrs"] == 2:
        return "profile", "VerifyTop.stress.cross_layer_issue"
    if p["l3.mshrs"] == 2:
        return "free", "VerifyTop.stress.no_refill_bubble"
    if p["l3.mshrs"] <= 4:
        return "eligible", "VerifyTop.restart.eligible_restart"
    return None


def tcl_list(values):
    # Brace quoting is literal in Tcl. Reject unbalanced or escaping paths.
    items = []
    for val in map(str, values):
        if any(ch in val for ch in "{}\\\r\n"):
            raise ValueError(f"unsupported character in Tcl argument {val!r}")
        items.append("{" + val + "}")
    return "[list " + " ".join(items) + "]"


def checked_window(directory, rtl, width):
    """Check the generator's synchronous RAM equations before witness-only substitution."""
    name = f"mem_0_{1 << width}x8"
    text = rtl.read_text()
    body = text.split("module " + name + "(", 1)[1].split("endmodule", 1)[0]
    equations = [f"Memory[0:{(1 << width)-1}]", "_RW0_raddr_d0 <= RW0_addr;",
                 "_RW0_ren_d0 <= RW0_en;", "_RW0_rmode_d0 <= RW0_wmode;",
                 "if (RW0_en & RW0_wmode & 1'h1)", "Memory[RW0_addr] <= RW0_wdata;",
                 "assign RW0_rdata = _RW0_ren_d0 & ~_RW0_rmode_d0 ? Memory[_RW0_raddr_d0] : 8'bx;"]
    if not all(body.count(eq) == 1 for eq in equations) or name + " mem_0_ext (" not in text:
        raise ValueError("generated physical RAM differs from the checked low-window model")
    path = directory / "window.sv"
    path.write_text((HERE / "window_ram.sv.in").read_text().replace("@MODULE@", name))
    return path


def query(root, p, suite, expected, stage, *, screen=False, guided=False):
    directory = root / stage
    directory.mkdir()
    width = p["ram.width"]
    rtl = root / "VerifyTop.sv"
    flags = [f"+define+ADDR_WIDTH={width}", f"+define+L3_SET_BITS={p['l3.sets'].bit_length()-1}"]
    if suite == "profile":
        flags.append("+define+PROFILE")
    if guided:
        flags.append("+define+GUIDED")
    sources = [HERE / name for name in SOURCES[suite]]
    if suite in {"bus", "rowprobe", "pressure", "warm"}:
        binding = directory / "bind.sv"
        binding.write_text(pair_bindings(p) if suite == "bus" else workload_binding(p, suite))
        sources.append(binding)
    window = ""
    if screen and width > 5:
        sources.append(HERE / "low_window.sv.in")
        if width > 12:
            window = checked_window(directory, rtl, width)
    if width == 32 and not screen:
        # Avoid Jasper's signed overflow of the generated unsized array upper bound.
        # This preserves the entire original array and every original address bit.
        decl = "Memory[0:4294967295]"
        raw = rtl.read_text()
        if raw.count(decl) != 1:
            raise ValueError("cannot identify full 32-bit backing memory")
        rtl = directory / "full-width.sv"
        rtl.write_text(raw.replace(decl, "Memory[0:33'd4294967295]"))
    core_or_bus = suite in {"core", "bus"}
    variables = dict(rtl=[rtl], helpers=[VERILOG / n for n in HELPERS], sources=sources,
                     flags=flags, window=[window] if window else [], suite=[suite],
                     symbolic_probe=[int(width > 12 and suite in {"bus", "crossed"})],
                     threads=[4 if suite in {"core", "bus", "free", "profile", "crossed"} and not screen else 2],
                     engines=["J", "L", "Ht", "Hp"] if core_or_bus else ["J", "Ht", "Hp", "B"],
                     seconds=[SECONDS[suite]], names=sorted(expected))
    # File-valued scalars are Tcl strings, even when the paths contain spaces.
    job = []
    for key, value in variables.items():
        expr = tcl_list(value)
        if key in {"rtl", "window", "suite", "symbolic_probe", "threads", "seconds"}:
            expr = f"[lindex {expr} 0]"
        job.append(f"set {key} {expr}")
    (directory / "job.tcl").write_text("\n".join(job) + "\n")
    cmd = ["codex-run", "jg", "-no_gui", "-allow_unsupported_OS", "-tcl", str(VERILOG / "verify.tcl")]
    (directory / "command.json").write_text(json.dumps(cmd) + "\n")
    with (directory / "jg.log").open("w") as log:
        result = subprocess.run(cmd, cwd=directory, stdout=log, stderr=subprocess.STDOUT)
    log = (directory / "jg.log").read_text()
    if result.returncode or "\nPARAM_SUITE_COMPLETE\n" not in log or "ERROR (" in log:
        raise RuntimeError(f"{stage}: Jasper did not finish cleanly, see {directory}/jg.log")
    lines = (directory / "states.tsv").read_text().splitlines()
    proof = lines[0].split("\t")
    if len(proof) != 2 or proof[0] != "prove_result":
        raise ValueError(f"{stage}: no terminal proof status")
    states = {}
    for line in lines[1:]:
        name, kind, status, processed, length = line.split("\t")
        wave = directory / "waves" / (name + ".vcd")
        if status in {"cex", "ar_cex", "covered"} and (int(length) <= 0 or not wave.stat().st_size):
            raise ValueError(f"{stage}: missing waveform for {name}")
        if name in states or expected.get(name) != kind:
            raise ValueError(f"{stage}: unexpected property {name} ({kind})")
        states[name] = (kind, status, processed)
    if states.keys() != expected.keys():
        raise ValueError(f"{stage}: incomplete manifest")
    return proof[1], states


def verify(root):
    p = json.loads((root / "candidate.json").read_text())
    groups = suites(p)
    shortcut = negative_query(p)
    states = {}
    outcomes = []
    def failed(items):
        return any(k == "assert" and s in {"cex", "ar_cex"} and run == "processed"
                   for k, s, run in items.values())
    if shortcut:
        suite, name = shortcut
        if name not in groups[suite][0]:
            raise ValueError("screen assertion must be required by the full contract")
        outcome, sample = query(root, p, suite, {name: "assert"}, "screen", screen=True)
        if failed(sample):
            states = sample
            outcomes.append(outcome)
    if not states:
        for suite, (asserts, covers) in groups.items():
            expected = dict.fromkeys(asserts, "assert") | dict.fromkeys(covers, "cover")
            outcome, batch = query(root, p, suite, expected, suite)
            if suite == "crossed" and not failed(batch):
                target = "VerifyTop.integr.crossed_refill_delivery"
                if batch[target][1] == "undetermined":
                    _, retry = query(root, p, suite, {target: "cover"}, "crossed-guided", guided=True)
                    if retry[target][1:] == ("covered", "processed"):
                        batch.update(retry)
            outcomes.append(outcome)
            states.update(batch)
            if failed(batch):
                break
    # An unfinished proof is eligible for bounded acceptance only at a fixed time limit.
    proof = "determined"
    if any(v == "time_limit" for v in outcomes):
        proof = "time_limit"
    if any(v not in {"determined", "proven", "covered", "cex", "time_limit"} for v in outcomes):
        proof = "unknown"
    (root / "property_manifest.tsv").write_text("".join(f"{n}\t{k}\tprocessed\n" for n,(k,_,_) in states.items()))
    (root / "property_status.tsv").write_text(f"prove_result\t{proof}\n" + "".join(
        f"{n}\t{k}\t{s}\t{r}\n" for n,(k,s,r) in states.items()))
    print("INTEGRATED_CONTRACT_COMPLETE", flush=True)


if __name__ == "__main__":
    verify(Path.cwd())
