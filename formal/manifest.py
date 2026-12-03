"""Independent expected names for generated and bound properties."""
import hashlib
import itertools
import json
from pathlib import Path

FORMAL = Path(__file__).resolve().parent

def core_manifest(candidate):
    assertions, covers = set(), set()
    for layer in ("l1", "l2"):
        ways, sets, mshrs = (candidate[f"{layer}.{key}"] for key in
                             ("ways", "sets", "mshrs"))
        for index in range(2):
            suffix = f"__{layer}_{index}"
            for family in ("way_index", "unique_live_tag", "address_decode",
                           "block_boundary", "block_size", "beat_shape", "mshr_capacity",
                           "mshr_progress", "beat_stable"):
                if family != "unique_live_tag":
                    assertions.add(f"VerifyTop.param_{family}{suffix}")
            for channel in ("c", "d"):
                assertions.add(f"VerifyTop.param_beat_stable{suffix}_{channel}")
                assertions.add(f"VerifyTop.param_beat_shape{suffix}_{channel}")
            for way in range(ways):
                assertions.add(f"VerifyTop.param_way_isolation{suffix}_{way}")
            for left, right in itertools.combinations(range(ways), 2):
                assertions.add(f"VerifyTop.param_unique_live_tag{suffix}_{left}_{right}")
            for left, right in itertools.combinations(range(mshrs), 2):
                assertions.add(f"VerifyTop.param_mshr_unique{suffix}_{left}_{right}")
            covers.add(f"VerifyTop.param_cover_two_mshrs{suffix}")
            covers.add(f"VerifyTop.param_cover_two_ways{suffix}")
            if layer == "l2":
                covers.add(f"VerifyTop.param_cover_miss{suffix}")
            covers.update(f"VerifyTop.param_cover_set{suffix}_{set}" for set in range(sets))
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
    for layer in ("l1", "l2", "l3"):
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


def suites(candidate):
    result = {"core": core_manifest(candidate)}
    for suite, names in json.loads((FORMAL / "properties.json").read_text()).items():
        result[suite] = (set(names["assert"]), set(names["cover"]))
    return result


def expected_manifest(candidate):
    groups = suites(candidate).values()
    return tuple(set.union(*items) for items in zip(*groups))


def contract_hash():
    digest = hashlib.sha256()
    for path in sorted(FORMAL.iterdir()):
        if path.is_file() and path.suffix in {".py", ".sv", ".json", ".in"}:
            digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()
