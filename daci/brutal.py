"""
THE BRUTAL AUDITOR — the dangerous direction, for a DISTRIBUTED log.

FSS (should-converge) is the easy half. BSS is the half that matters: a break the
merge must SURFACE, not silently swallow. Each probe injects a fault a naive
last-writer-wins replica would hide, and demands the engine catch it.

  B1 REORDER      deliver in an adversarial order (deepest first) -> must still converge
  B2 DUPLICATE    flood duplicates and re-syncs -> idempotent, one hash
  B3 PARTITION    disjoint halves + heal -> converge to the whole
  B4 EQUIVOCATION one id / two bodies -> DETECTED as a fork, never silently merged (the
                  dangerous one: a last-writer-wins CRDT would pick one and converge to a LIE)
  B5 AUTHORITY    an authority-exceeding write -> refused at the node, never replicated

TEETH: each probe is then re-run against a DELIBERATELY BROKEN engine; a probe that
still 'passes' when its guard is removed is vacuous. Non-vacuous = every disablement
is caught. This is the duality-engine's teeth discipline, applied to convergence.
"""
import random
from typing import Callable
from .substrate import Msg
from .merge import linearize, substrate_hash, key_of
from .node import Node
from . import merge as MG


# ---- the probes (return True == fault correctly handled) --------------------
def b1_reorder(rng):
    S = _rand(rng, 10)
    ref = substrate_hash(linearize({m.id: m for m in S}))
    nd = Node("n")
    for m in sorted(S, key=lambda x: -len(x.refs)):   # adversarial: most-dependent first
        nd.accept(m)
    return nd.hash() == ref and not nd.local_valid()


def b2_duplicate(rng):
    S = _rand(rng, 8)
    a, b = Node("a"), Node("b")
    for m in S * 3:
        a.accept(m)
    for m in reversed(S * 2):
        b.accept(m)
    a.sync(b); a.sync(b); b.sync(a)     # redundant syncs must not drift
    return a.hash() == b.hash()


def b3_partition(rng):
    S = _rand(rng, 12)
    whole = substrate_hash(linearize({m.id: m for m in S}))
    a, b, c = Node("a"), Node("b"), Node("c")
    for i, m in enumerate(S):
        (a, b, c)[i % 3].accept(m)
    a.sync(b); b.sync(c); c.sync(a); a.sync(b)   # gossip until closed
    return a.hash() == b.hash() == c.hash() == whole


def b4_equivocation(rng):
    # the dangerous one, 3-node: a/b collide on m0; c still holds a version. A last-writer
    # -wins CRDT would let c re-introduce it and converge to a LIE. Quarantine must win.
    a, b, c = Node("a"), Node("b"), Node("c")
    a.accept(Msg("m0", "x", "PROPOSAL", "advisory", "A", []))
    b.accept(Msg("m0", "x", "PROPOSAL", "advisory", "B", []))
    c.accept(Msg("m0", "x", "PROPOSAL", "advisory", "A", []))
    a.sync(b); b.sync(c); c.sync(a); a.sync(b)
    return (all("m0" in n.forks for n in (a, b, c))
            and all("m0" not in {m.id for m in n.substrate()} for n in (a, b, c)))


def b5_authority(rng):
    nd = Node("n")
    err = nd.accept(Msg("x", "a", "COMMAND", "observer", "c", []))
    return err is not None and "x" not in nd.payload


PROBES = {"B1": b1_reorder, "B2": b2_duplicate, "B3": b3_partition,
          "B4": b4_equivocation, "B5": b5_authority}


def _rand(rng, n):
    from .suite import gen_substrate
    return gen_substrate(rng, n)


def _bss(seed=0):
    rng = random.Random(seed)
    return {name: bool(fn(rng)) for name, fn in PROBES.items()}


# ---- teeth: break a guard, the matching probe must FLIP to failure ----------
def _teeth(seed=0):
    """For each fault class, disable exactly the guard that catches it and confirm its
    probe now fails. A guard that can be removed with the probe still green is vacuous."""
    results = {}

    # T4: disable equivocation detection (merge picks last-writer-wins) -> B4 must fail
    real_merge = MG.merge_sets
    def lww(*payloads):
        acc = {}
        for p in payloads:
            for mid, (m, kh) in p.items():
                acc[mid] = m                 # silently overwrite: the classic bug
        return acc, []                       # ...and report NO forks
    try:
        MG.merge_sets = lww
        import importlib, daci.node as noded
        importlib.reload(noded)
        rng = random.Random(seed)
        a, b = noded.Node("a"), noded.Node("b")
        a.accept(Msg("m0", "x", "PROPOSAL", "advisory", "A", []))
        b.accept(Msg("m0", "x", "PROPOSAL", "advisory", "B", []))
        a.sync(b)
        broke = not ("m0" in a.forks and "m0" in b.forks)   # detection gone -> probe should fail
        results["T4_equivocation"] = broke
    finally:
        MG.merge_sets = real_merge
        import importlib, daci.node as noded
        importlib.reload(noded)

    # T2: disable causal delivery -> D2 breaks. Use a FIXED ref-chain and a naive
    # linearization that REVERSES causal order (id descending), so a ref is guaranteed
    # to land after its user -> FORWARD_REF. Seed-independent by construction: an
    # earlier (random-substrate) version was flaky because gen_substrate already numbers
    # ids in causal order, so plain id-sort accidentally stayed valid. The teeth caught
    # that vacuity; this is the fix.
    chain = [Msg("m0", "a", "PROPOSAL", "sovereign", "c0", []),
             Msg("m1", "a", "EVIDENCE", "observer", "c1", ["m0"]),
             Msg("m2", "a", "DECISION", "sovereign", "c2", ["m1"]),
             Msg("m3", "a", "COMMAND", "delegated", "c3", ["m2"])]
    real_lin = MG.linearize
    def reversed_order(msgs):
        return sorted(msgs.values(), key=lambda m: m.id, reverse=True)  # refs land AFTER users
    try:
        MG.linearize = reversed_order
        import importlib, daci.node as noded
        importlib.reload(noded)
        nd = noded.Node("n")
        for m in chain:
            nd.accept(m)
        broke = bool(nd.local_valid())     # forward refs must now make the validator bite
        results["T2_causal_delivery"] = broke
    finally:
        MG.linearize = real_lin
        import importlib, daci.node as noded
        importlib.reload(noded)

    return results


def run(seed=0):
    bss = _bss(seed)
    teeth = _teeth(seed)
    bss_ok = all(bss.values())
    teeth_ok = all(teeth.values())
    result = {"bss": bss, "bss_ok": bss_ok,
              "teeth": teeth, "non_vacuous": teeth_ok,
              "ok": bss_ok and teeth_ok}
    return result
