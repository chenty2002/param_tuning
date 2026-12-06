"""Independent expected names for generated and bound properties."""
import hashlib
import itertools
import json
from pathlib import Path

FORMAL = Path(__file__).resolve().parent

def core_manifest(candidate):
    assertions, covers = set(), set()
    ways, sets, mshrs = (candidate[f"l2.{key}"] for key in ("ways", "sets", "mshrs"))
    for index in range(2):
        suffix = f"__l2_{index}"
        for family in ("way_index", "address_decode", "block_boundary", "block_size",
                       "beat_shape", "mshr_capacity", "mshr_progress", "beat_stable"):
            assertions.add(f"VerifyTop.param_{family}{suffix}")
        for channel in ("c", "d"):
            for family in ("beat_stable", "beat_shape"):
                assertions.add(f"VerifyTop.param_{family}{suffix}_{channel}")
        for way in range(ways):
            assertions.add(f"VerifyTop.param_way_isolation{suffix}_{way}")
        for left, right in itertools.combinations(range(ways), 2):
            assertions.add(f"VerifyTop.param_unique_live_tag{suffix}_{left}_{right}")
        for left, right in itertools.combinations(range(mshrs), 2):
            assertions.add(f"VerifyTop.param_mshr_unique_within_channel{suffix}_{left}_{right}")
        for family in ("two_mshrs", "two_ways", "miss"):
            covers.add(f"VerifyTop.param_cover_{family}{suffix}")
        covers.update(f"VerifyTop.param_cover_set{suffix}_{row}" for row in range(sets))
        suffix = f"__generator_{index}"
        for family in ("beat_stable", "a_backpressure"):
            assertions.add(f"VerifyTop.param_{family}{suffix}")
        for slot in range(candidate["l1.mshrs"]):
            for family in ("alloc_idle", "install", "retire"):
                assertions.add(f"VerifyTop.param_{family}{suffix}_{slot}")
        covers.add(f"VerifyTop.param_cover_two_sources{suffix}")
    l3_ways = candidate["l3.ways"]
    l3_mshrs = candidate["l3.mshrs"]
    assertions.update(f"VerifyTop.param_{family}__l3" for family in
                      ("way_index", "address_decode", "mshr_capacity", "mshr_progress",
                       "block_boundary", "block_size", "beat_shape", "beat_stable"))
    for channel in ("c", "d"):
        assertions.add(f"VerifyTop.param_beat_stable__l3_{channel}")
        assertions.add(f"VerifyTop.param_beat_shape__l3_{channel}")
    assertions.update(f"VerifyTop.param_way_isolation__l3_{way}"
                      for way in range(l3_ways))
    assertions.update(f"VerifyTop.param_unique_live_tag__l3_{left}_{right}"
                      for left, right in itertools.combinations(range(l3_ways), 2))
    assertions.update(f"VerifyTop.param_mshr_unique__l3_{left}_{right}"
                      for left, right in itertools.combinations(range(l3_mshrs), 2))
    covers.update({"VerifyTop.param_cover_two_ways__l3",
                   "VerifyTop.param_cover_two_mshrs__l3"})
    covers.update(f"VerifyTop.param_cover_set__l3_{set}"
                  for set in range(candidate["l3.sets"]))
    assertions.update({"VerifyTop.param_block_assembly__l3",
                       "VerifyTop.param_block_assembly__l3_pair",
                       "VerifyTop.param_ram_data__readback",
                       "VerifyTop.param_ram_lanes__masked_write"})
    covers.add("VerifyTop.param_cover_ram_readback")
    for layer in ("l2", "l3"):
        for index in range(1 if layer == "l3" else 2):
            suffix = layer if layer == "l3" else f"{layer}_{index}"
            assertions.add(f"VerifyTop.param_a_backpressure__{suffix}")
            if layer != "l3":
                assertions.add(f"VerifyTop.param_link_source__{suffix}")
                covers.add(f"VerifyTop.param_cover_link_complete__{suffix}")
            for slot in range(candidate[f"{layer}.mshrs"]):
                for family in ("slot_idle", "slot_install", "slot_retire"):
                    assertions.add(f"VerifyTop.param_{family}__{suffix}_{slot}")
                if layer != "l3":
                    for family in ("link_match", "link_reuse"):
                        assertions.add(f"VerifyTop.param_{family}__{suffix}_{slot}")
    covers.add("VerifyTop.param_cover_concurrent_set_probe__l3")
    return assertions, covers


def suites(candidate, *, pair_probe=False):
    result = {"core": core_manifest(candidate)}
    for suite, names in json.loads((FORMAL / "properties.json").read_text()).items():
        result[suite] = (set(names["assert"]), set(names["cover"]))
    if pair_probe:
        result["burst"] = (set(), {f"VerifyTop.workload.{name}" for name in
                                   ("two_with_probe", "outer_three", "combined")})
    return result


def expected_manifest(candidate, *, pair_probe=False):
    groups = suites(candidate, pair_probe=pair_probe).values()
    return tuple(set.union(*items) for items in zip(*groups))


def contract_hash():
    digest = hashlib.sha256()
    for path in sorted(FORMAL.iterdir()):
        if path.is_file() and path.suffix in {".py", ".sv", ".json", ".in"}:
            digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()
