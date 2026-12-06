"""Execute isolated assumption environments and export one candidate's evidence."""
import argparse
import json
from pathlib import Path
import subprocess

from bindings import HERE, burst_binding, row_binding
from manifest import suites

VERILOG = HERE.parent / "verilog"
HELPERS = ("LogPerfHelper.v", "ResetCounter.sv", "STD_CLKGT_func.v", "ClockGate.v", "TLLogWriter.v")
SOURCES = {
    "core": (),
    "eligible": ("Restart.sv", "restart_bind.sv"),
    "rows": ("RowProbe.sv",),
    "burst": ("Burst.sv",),
}
SECONDS = dict(core=180, eligible=60, rows=60, burst=60)


def negative_query(p):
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


def query(root, p, suite, expected, stage, *, screen=False, pair_probe=False):
    directory = root / stage
    directory.mkdir()
    width = p["ram.width"]
    rtl = root / "VerifyTop.sv"
    flags = [f"+define+ADDR_WIDTH={width}", f"+define+L3_SET_BITS={p['l3.sets'].bit_length()-1}"]
    sources = [HERE / name for name in SOURCES[suite]]
    if suite in {"rows", "burst"}:
        binding = directory / "bind.sv"
        if suite == "burst" and pair_probe:
            sources.append(HERE / "PairProbe.sv")
        binding.write_text(row_binding(p) if suite == "rows" else burst_binding(p, pair_probe=pair_probe))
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
    variables = dict(rtl=[rtl], helpers=[VERILOG / n for n in HELPERS], sources=sources,
                     flags=flags, window=[window] if window else [], suite=[suite],
                     threads=[4 if suite == "core" else 2],
                     engines=["J", "L", "Ht", "Hp"] if suite == "core" else ["J", "Ht", "Hp", "B"],
                     seconds=[SECONDS[suite]], names=sorted(expected))
    # File-valued scalars are Tcl strings, even when the paths contain spaces.
    job = []
    for key, value in variables.items():
        expr = tcl_list(value)
        if key in {"rtl", "window", "suite", "threads", "seconds"}:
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


def verify(root, *, pair_probe=False):
    p = json.loads((root / "candidate.json").read_text())
    groups = suites(p, pair_probe=pair_probe)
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
            outcome, batch = query(root, p, suite, expected, suite, pair_probe=pair_probe)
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair-probe", action="store_true")
    verify(Path.cwd(), pair_probe=parser.parse_args().pair_probe)
