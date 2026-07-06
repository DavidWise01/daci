"""
THE DACI SUITE — the seven distributed properties, curated + seeded fuzz.

Mirrors Continuity's C1-C6. Where Continuity proved one substrate has two faithful
skins, DACI proves one substrate has N faithful REPLICAS.

  D1 LOCAL-VALID       every node's materialized substrate passes the substrate validator
  D2 CAUSAL-DELIVERY   at every step of any delivery order, no dangling/forward ref shows
  D3 CONVERGENCE (SEC) nodes fed the same set in ANY orders materialize the identical hash
  D4 MONOTONIC/IDEMPOTENT  re-delivering a message changes nothing (grow-only set)
  D5 AUTHORITY-PRESERVED   an authority-exceeding message is refused at the node door
  D6 PARTITION-HEAL    two partitions accept disjoint halves, then sync -> converge
  D7 EQUIVOCATION-DETECT   one id, two bodies -> quarantined as a fork, never merged blind

Determinism: seeded RNG, so `run()` is reproducible and its result hash is stable.
"""
import random
from typing import List, Dict
from .substrate import Msg, validate, ROLE_MIN_AUTHORITY
from .merge import merge_sets, linearize, substrate_hash, key_of
from .node import Node, converged
from .canonical import canon, sha

ROLES_BY_AUTH = {  # pick a role whose lattice admits the chosen authority
    "sovereign": ["COMMAND", "DECISION", "DELEGATE", "PROPOSAL", "QUESTION", "EVIDENCE", "CODE"],
    "delegated": ["COMMAND", "DECISION", "DELEGATE", "PROPOSAL", "QUESTION", "EVIDENCE", "CODE"],
    "advisory":  ["PROPOSAL", "QUESTION", "EVIDENCE", "CODE"],
    "observer":  ["QUESTION", "EVIDENCE"],
}
AUTHS = ["sovereign", "delegated", "advisory", "observer"]


def gen_substrate(rng: random.Random, n: int) -> List[Msg]:
    """A random VALID substrate: n messages, each refs a random subset of earlier ids,
    authority always within the role lattice. Deterministic given rng."""
    S: List[Msg] = []
    for i in range(n):
        auth = rng.choice(AUTHS)
        role = rng.choice(ROLES_BY_AUTH[auth])
        k = rng.randint(0, min(2, i))
        refs = rng.sample([m.id for m in S], k) if k and S else []
        S.append(Msg(id=f"m{i}", frm=f"a{rng.randint(0,3)}", role=role,
                     authority=auth, content=f"c{i}", refs=refs))
    return S


def _payload(msgs: List[Msg]) -> Dict:
    return {m.id: (m, key_of(m)) for m in msgs}


def prop_D1_D3(rng: random.Random, S: List[Msg], n_nodes: int = 4) -> dict:
    """Feed the SAME message set to N nodes in N independent random orders; each must
    materialize a valid substrate (D1) and all must share one hash (D3/SEC)."""
    ref = substrate_hash(linearize({m.id: m for m in S}))
    nodes = []
    for _ in range(n_nodes):
        order = S[:]; rng.shuffle(order)
        nd = Node("n")
        for m in order:
            nd.accept(m)
        nodes.append(nd)
    d1 = all(not nd.local_valid() for nd in nodes)
    d3 = converged(nodes) and (nodes[0].hash() == ref if nodes else True)
    return {"D1": d1, "D3": d3}


def prop_D2(rng: random.Random, S: List[Msg]) -> bool:
    """Deliver in a random order; after EACH delivery the materialized substrate is
    valid (no dangling/forward ref ever shows). Buffered msgs wait, they don't leak."""
    order = S[:]; rng.shuffle(order)
    nd = Node("n")
    for m in order:
        nd.accept(m)
        if nd.local_valid():      # any intermediate invalidity is a D2 failure
            return False
    return len(nd.substrate()) == len(S)   # and everything eventually delivers


def prop_D4(rng: random.Random, S: List[Msg]) -> bool:
    """Idempotency: deliver the whole set, hash; deliver every message AGAIN, re-hash.
    A grow-only set is unchanged by re-delivery."""
    nd = Node("n")
    for m in S:
        nd.accept(m)
    h1 = nd.hash()
    for m in S + S:
        nd.accept(m)
    return nd.hash() == h1


def prop_D5() -> bool:
    """An authority-exceeding message is refused at the door (curated)."""
    nd = Node("n")
    bad = Msg(id="x", frm="a", role="DECISION", authority="advisory", content="c", refs=[])
    err = nd.accept(bad)
    return err is not None and err.startswith("AUTHORITY_EXCEEDED") and "x" not in nd.payload


def prop_D6(rng: random.Random, S: List[Msg]) -> bool:
    """Partition: split the set disjointly, two nodes accept different halves, then sync.
    Both converge to the whole-set hash (the AP corner: available apart, consistent healed)."""
    whole = substrate_hash(linearize({m.id: m for m in S}))
    a, b = Node("a"), Node("b")
    for i, m in enumerate(S):
        (a if i % 2 == 0 else b).accept(m)
    a.sync(b)
    return a.hash() == b.hash() == whole


def prop_D7() -> bool:
    """Equivocation, 3-node gossip: one id with two bodies collides at a/b, and a THIRD
    node c still holds one version. After full gossip the fork must be quarantined on ALL
    THREE and materialized on none — the quarantine has to propagate as a grow-only set,
    or c re-introduces the message it still holds. (A 2-node-only test misses this.)"""
    a, b, c = Node("a"), Node("b"), Node("c")
    a.accept(Msg(id="m0", frm="x", role="PROPOSAL", authority="advisory", content="redis", refs=[]))
    b.accept(Msg(id="m0", frm="x", role="PROPOSAL", authority="advisory", content="memcached", refs=[]))
    c.accept(Msg(id="m0", frm="x", role="PROPOSAL", authority="advisory", content="redis", refs=[]))
    a.sync(b); b.sync(c); c.sync(a); a.sync(b)          # gossip until closed
    fork_all = all("m0" in nd.forks for nd in (a, b, c))
    none_materialized = all("m0" not in {m.id for m in nd.substrate()} for nd in (a, b, c))
    return fork_all and none_materialized


def run(seed: int = 0, fuzz: int = 2000) -> dict:
    rng = random.Random(seed)
    counts = {k: 0 for k in ["D1", "D2", "D3", "D4", "D6"]}
    total = 0
    for _ in range(fuzz):
        S = gen_substrate(rng, rng.randint(1, 14))
        r13 = prop_D1_D3(rng, S)
        counts["D1"] += r13["D1"]; counts["D3"] += r13["D3"]
        counts["D2"] += prop_D2(rng, S)
        counts["D4"] += prop_D4(rng, S)
        counts["D6"] += prop_D6(rng, S)
        total += 1
    curated = {"D5": prop_D5(), "D7": prop_D7()}
    fuzz_ok = all(counts[k] == total for k in counts)
    ok = fuzz_ok and all(curated.values())
    result = {
        "seed": seed, "fuzz_cases": total,
        "fuzz_pass": {k: counts[k] for k in counts},
        "curated": curated,
        "all_pass": ok,
    }
    result["hash"] = sha(canon({k: result[k] for k in
                                ["fuzz_cases", "fuzz_pass", "curated", "all_pass"]}))[:12]
    return result
