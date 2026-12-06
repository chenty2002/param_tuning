#!/usr/bin/env python3
"""Run one ordered candidate with isolated Mill and JG evidence."""

import argparse
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from formal.manifest import contract_hash, expected_manifest
from provenance import git_revision, git_state
from search import (FEASIBLE, PAIR_PROBE_RUNS, PROJECT, PROPERTY_NAMES, RUNS, VERILOG,
                    helper_hashes, inspect, parse_config, prepare)


TCL = VERILOG / "verify.tcl"
MILL = Path.home() / "mill"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_resume(saved, current, output):
    provenance = ("candidate", "source_sha256", "source_state", "submodule_revisions",
                  "tcl_sha256", "helper_sha256", "contract_sha256")
    if saved.get("pair_probe", False) != current.get("pair_probe", False):
        raise ValueError("resume workload differs from the requested workload")
    if any(key not in saved or key not in current or saved[key] != current[key] for key in provenance):
        raise ValueError("resume provenance differs from current sources")
    if saved.get("sv_sha256") != sha(output):
        raise ValueError("resume SV differs from saved generation evidence")


def execute(command, cwd, log, timeout):
    start = time.monotonic()
    with log.open("w") as stream:
        try:
            process = subprocess.Popen(command, cwd=cwd, stdout=stream,
                                       stderr=subprocess.STDOUT, start_new_session=True)
        except OSError as error:
            stream.write(f"SPAWN_ERROR: {error}\n")
            return -1, time.monotonic() - start
        try:
            return process.wait(timeout=timeout), time.monotonic() - start
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
            stream.write(f"\nEXTERNAL_TIMEOUT after {timeout}s\n")
            return None, time.monotonic() - start


def generation_failure(log):
    # Parameter-dependent elaboration failures can exclude a candidate. A broken build cannot.
    if "requirement failed:" in log and "java.lang.IllegalArgumentException" in log:
        return "compile_failed"
    return "tool_failed"


def parse_jg(directory, log, candidate=None, *, pair_probe=False):
    raw = log.read_text()
    manifest = directory / "property_manifest.tsv"
    statuses = directory / "property_status.tsv"
    if not manifest.exists():
        return "tool_failed", "JG did not export the property manifest", {}, {}
    entries = [line.split("\t") for line in manifest.read_text().splitlines()]
    if (not entries or any(len(item) != 3 or item[1] not in {"assert", "cover"}
                           for item in entries) or
            len({item[0] for item in entries}) != len(entries)):
        return "property_missing", "malformed or duplicate property manifest", {}, {}
    assertions = [item[0] for item in entries if len(item) >= 2 and item[1] == "assert"]
    covers = [item[0] for item in entries if len(item) >= 2 and item[1] == "cover"]
    if not statuses.exists() and candidate is None and not covers:
        return "property_missing", "incomplete parameter property or cover manifest", {}, {}
    if not statuses.exists() and candidate is not None:
        return "property_missing", "incomplete property export", {}, {}
    if not statuses.exists() or "ERROR" in raw or "EXTERNAL_TIMEOUT" in raw:
        return "tool_failed", "JG did not finish status export", {}, {}
    lines = [line.split("\t") for line in statuses.read_text().splitlines()]
    if not lines or len(lines[0]) != 2 or lines[0][0] != "prove_result":
        return "unknown", "missing proof return status", {}, {}
    proof_return = lines[0][1]
    if (any(len(item) != 4 for item in lines[1:]) or
            len({item[0] for item in lines[1:]}) != len(lines) - 1):
        return "unknown", "malformed or duplicate property status", {}, {}
    states = {item[0]: (item[1], item[2], item[3]) for item in lines[1:] if len(item) == 4}
    if set(states) != set(assertions + covers):
        return "property_missing", "status list differs from manifest", {}, {}
    if (any(states[name][0] != "assert" for name in assertions) or
            any(states[name][0] != "cover" for name in covers)):
        return "property_missing", "property types differ from manifest", {}, {}
    properties = {name: states[name][1] for name in assertions}
    coverage = {name: {"reached": states[name][1] == "covered"} for name in covers}
    actual_a = {n.rsplit("::", 1)[-1] for n in assertions}
    actual_c = {n.rsplit("::", 1)[-1] for n in covers}
    if candidate is not None:
        wanted_a, wanted_c = expected_manifest(candidate, pair_probe=pair_probe)
        if not (actual_a <= wanted_a and actual_c <= wanted_c):
            return "property_missing", "unexpected property or type", properties, coverage
        complete = actual_a == wanted_a and actual_c == wanted_c
        if not complete:
            for name in assertions:
                kind, state, run = states[name]
                label = name.rsplit("::", 1)[-1]
                if (state in {"cex", "ar_cex"} and run == "processed"
                        and "INTEGRATED_CONTRACT_COMPLETE" in raw.splitlines()
                        and any(w.stat().st_size for w in directory.glob(f"*/waves/{label}.vcd"))):
                    return "cex", "required assertion has a witnessed counterexample", properties, coverage
            return "property_missing", "property manifest differs from candidate geometry", properties, coverage
    elif not covers or not PROPERTY_NAMES <= {
            "param_" + n.rsplit("param_", 1)[1].split("__", 1)[0] for n in assertions if "param_" in n}:
        return "property_missing", "incomplete parameter property or cover manifest", {}, {}
    if candidate is not None:
        if "INTEGRATED_CONTRACT_COMPLETE" not in raw.splitlines():
            return "tool_failed", "missing integrated completion marker", properties, coverage
        for name, (_, state, run) in states.items():
            if state in {"cex", "ar_cex", "covered"}:
                label = name.rsplit("::", 1)[-1]
                if run != "processed" or not any(
                        w.stat().st_size for w in directory.glob(f"*/waves/{label}.vcd")):
                    return "unknown", "missing processed witness", properties, coverage
    if any(state in {"cex", "ar_cex"} for state in properties.values()):
        return "cex", "parameter assertion has a counterexample", properties, coverage
    if any(states[name][2] != "processed" for name in assertions + covers):
        return "unknown", "target property was not processed", properties, coverage
    if candidate is not None:
        for states_file in directory.glob("*/states.tsv"):
            outcome, *rows = states_file.read_text().splitlines()
            # An unrelated suite timing out cannot legitimize an unfinished assertion here.
            for line in rows:
                _, kind, state, _, _ = line.split("\t")
                if kind == "assert" and state != "proven" and outcome != "prove_result\ttime_limit":
                    return "unknown", "unfinished assertion outside a fixed suite limit", properties, coverage
    if not all(item["reached"] for item in coverage.values()):
        return "unknown", "required parameter cover not reached", properties, coverage
    if proof_return in {"determined", "proven", "covered"} and all(
        state == "proven" for state in properties.values()
    ):
        return "feasible_proved", "all parameter assertions proved", dict.fromkeys(properties, "proved"), coverage
    if proof_return == "time_limit" and all(
        state in {"proven", "undetermined", "bounded_proven_auto", "bounded_proven_user"}
        for state in properties.values()
    ):
        normalized = {name: "proved" if state == "proven" else "bounded_no_cex"
                      for name, state in properties.items()}
        return "bounded_no_cex", "fixed proof time limit reached without counterexample", normalized, coverage
    return "unknown", f"unresolved proof return: {proof_return}", properties, coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("search.json"))
    parser.add_argument("--runs", type=Path,
                        help="directory for candidate snapshots, logs and waveforms")
    parser.add_argument("--pair-probe", action="store_true",
                        help="require two Generator Acquires with a Probe and three Acquires per L2 link")
    parser.add_argument("--recheck", action="store_true",
                        help="independently regenerate and verify the selected candidate")
    parser.add_argument("--search", action="store_true",
                        help="run ordered candidates and independent recheck until done or blocked")
    resumes = parser.add_mutually_exclusive_group()
    resumes.add_argument("--resume-generated", action="store_true",
                         help="continue a candidate with existing SV and generate.log")
    resumes.add_argument("--finalize-existing", action="store_true",
                         help="classify an already completed candidate without rerunning tools")
    args = parser.parse_args()
    if args.search and (args.recheck or args.resume_generated or args.finalize_existing):
        parser.error("--search cannot be combined with recheck/resume/finalize")
    ranges, cap = parse_config(args.config)
    pair_probe = args.pair_probe
    runs = (args.runs or (PAIR_PROBE_RUNS if pair_probe else RUNS)).resolve()
    report = inspect(ranges, cap, runs, pair_probe=pair_probe)
    if args.search:
        runs.mkdir(parents=True, exist_ok=True)
        (runs / "search_summary.json").write_text(json.dumps(report, indent=2) + "\n")
        if not pair_probe and runs == RUNS.resolve():
            (VERILOG / "search_summary.json").write_text(json.dumps(report, indent=2) + "\n")
    recheck = args.recheck or (args.search and report["verdict"] == "pending_recheck")
    row = report["best"] if recheck else report["next"]
    if row is None:
        print(json.dumps(report, indent=2), flush=True)
        return
    if recheck:
        row = dict(row, path=row["path"] + "-recheck")
        Path(row["path"]).mkdir(parents=True, exist_ok=True)
        snapshot = Path(row["path"]) / "candidate.json"
        if snapshot.exists() and json.loads(snapshot.read_text()) != row["candidate"]:
            raise ValueError("conflicting recheck candidate snapshot")
        if not snapshot.exists():
            snapshot.write_text(json.dumps(row["candidate"], indent=2, sort_keys=True) + "\n")
    else:
        prepare(ranges, runs, row, pair_probe=pair_probe)
    provenance = provenance_for(args.config) | {"pair_probe": pair_probe}
    run_candidate(row, provenance, recheck_of=report["best"] if recheck else None,
                  resume=args.resume_generated, finalize=args.finalize_existing)
    return args.search


def provenance_for(config):
    dependencies = ("coupledL2", "coupledL2/HuanCun", "coupledL2/rocket-chip", "coupledL2/utility")
    return {
        "source_revision": git_revision(PROJECT),
        "source_sha256": sha(PROJECT / "src/test/scala/coupledL2Verification/VerifyTop.scala"),
        "source_state": git_state(PROJECT),
        "submodule_revisions": {name: git_state(PROJECT / name) for name in dependencies},
        "contract_sha256": contract_hash(),
        "tcl_sha256": sha(TCL),
        "config_sha256": sha(config),
        "helper_sha256": helper_hashes(),
        "generate_log": "generate.log",
        "jg_log": "jg.log",
    }


def run_candidate(row, provenance, *, recheck_of=None, resume=False, finalize=False,
                  generator=None):
    directory = Path(row["path"])
    output = directory / "VerifyTop.sv"
    result_path = directory / "result.json"
    if result_path.exists() or (output.exists() and not (resume or finalize)):
        raise FileExistsError(f"candidate has existing output; preserve and review: {directory}")
    if (resume or finalize) and (
            not output.is_file() or not (directory / "generate.log").is_file()):
        raise ValueError("resume requires generated SV/log and no JG run")
    if resume and (directory / "jg.log").exists():
        raise ValueError("JG evidence exists; use --finalize-existing after it completes")
    if finalize and not all((directory / name).is_file() for name in
                                          ("jg.log", "property_manifest.tsv", "property_status.tsv")):
        raise ValueError("finalize requires completed JG evidence")
    start = time.monotonic()
    result = dict(provenance, candidate=row["candidate"], rank=row["rank"])
    pair_probe = result.get("pair_probe", False)
    metadata = directory / "run_metadata.json"
    if resume or finalize:
        if not metadata.is_file():
            raise ValueError("resume requires saved run_metadata.json provenance")
        saved = json.loads(metadata.read_text())
        validate_resume(saved, result, output)
        result = saved
    else:
        if metadata.exists():
            raise FileExistsError(f"existing run metadata; preserve and review: {metadata}")
        metadata.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    command = list(generator) if generator else ["codex-run", str(MILL), "-i", "CoupledL2Verification.test.runMain",
               "coupledL2Verification.ParamVerifyTop"]
    command.extend(f"{key}={value}" for key, value in sorted(row["candidate"].items()))
    command.append(f"output={output}")
    if not (resume or finalize):
        (directory / "generation-command.json").write_text(json.dumps(command) + "\n")
    code, seconds = (0, 0.0) if (resume or finalize) else execute(
        command, directory if generator else PROJECT, directory / "generate.log", 900)
    if not (resume or finalize):
        result["generate_seconds"] = seconds
    result["resumed_generated"] = resume or finalize
    if code is None:
        result.update(status="tool_failed", reason="Mill process watchdog expired")
    elif code == -1:
        result.update(status="tool_failed", reason="Mill process could not start")
    elif code != 0:
        status = generation_failure((directory / "generate.log").read_text())
        result.update(status=status, reason=f"RTL generator exited with status {code}; see generate.log")
    elif not output.is_file():
        result.update(status="tool_failed", reason="Mill returned without VerifyTop.sv")
    else:
        result["sv_sha256"] = sha(output)
        metadata.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        verify_command = [sys.executable, "-B", str(TCL.parent.parent / "formal/verify.py")]
        if pair_probe:
            verify_command.append("--pair-probe")
        code, seconds = (0, 0.0) if finalize else execute(
            verify_command, directory, directory / "jg.log", 2100)
        result["jg_seconds"] = seconds
        if code is None:
            result.update(status="tool_failed", reason="JG process watchdog expired")
        elif code != 0:
            result.update(status="tool_failed", reason=f"JG exit status {code}")
        else:
            status, reason, properties, coverage = parse_jg(directory, directory / "jg.log",
                                                             row["candidate"], pair_probe=pair_probe)
            result.update(status=status, reason=reason, properties=properties, coverage=coverage)
            if status in FEASIBLE:
                mill_version = subprocess.check_output(
                    ["codex-run", str(MILL), "-i", "--version"],
                    cwd=PROJECT, text=True).splitlines()[0]
                jg_version = (directory / "core/jg.log").read_text().splitlines()[0]
                result.update(property_version=result["source_sha256"],
                              assumption_version=result["contract_sha256"],
                              tool_versions={"mill": mill_version, "jg": jg_version},
                              expected_properties=list(properties),
                              expected_coverage=list(coverage))
    result["elapsed_seconds"] = time.monotonic() - start
    if recheck_of and result["status"] in FEASIBLE:
        reference = json.loads((Path(recheck_of["path"]) / "result.json").read_text())
        keys = ("sv_sha256", "source_sha256", "source_state", "submodule_revisions",
                "tcl_sha256", "helper_sha256", "contract_sha256")
        if any(result[key] != reference[key] for key in keys):
            result.update(status="tool_failed", reason="recheck artifact hashes differ from selected run")
        result["recheck_of"] = recheck_of["hash"]
    result_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"rank": row["rank"], "status": result["status"],
                      "reason": result["reason"], "path": str(directory)}, indent=2), flush=True)
    return result["status"]


if __name__ == "__main__":
    while main():
        pass
