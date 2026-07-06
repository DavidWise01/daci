"""
THE MERGE — DACI's convergence core.

CONTINUITY validated ONE substrate on ONE node. DACI is that same substrate
REPLICATED across N nodes with no shared memory and no coordinator, that must
converge to the byte-identical substrate. The third brother is the substrate,
distributed.

The design that makes convergence *provable by construction*:

  1. A node's knowledge is a GROW-ONLY SET of messages keyed by id (a CvRDT).
     Union is commutative, associative, idempotent — the CRDT merge.
  2. The materialized substrate is a PURE FUNCTION of that set: a deterministic
     causal linearization (topological order of the refs-DAG, tie-broken by id).
  Therefore any two nodes holding the SAME set produce the byte-identical
  substrate. Strong Eventual Consistency (SEC) falls out of (1)+(2) — no vector
  clocks, no consensus round, no coordinator.

The one thing a distributed log must never do silently is EQUIVOCATE — let one id
carry two different bodies (a two-faced write / Byzantine fork). MACI's rule was
"never silently drop"; DACI's is "never silently MERGE a fork." The merge DETECTS
an id that disagrees across replicas and quarantines it, exactly as the shadow
channel refuses to fold a channel it can't verify.
"""
from typing import Dict, List, Tuple
from .substrate import Msg, substrate_key
from .canonical import canon, sha


# ---- the CvRDT payload: id -> canonical message key -------------------------
def key_of(m: Msg) -> str:
    """A message's content-identity: the canonical bytes of everything but nothing
    external. Two Msgs with the same id but different key_of are an equivocation."""
    return sha(canon(m.key()))


def merge_sets(*payloads: Dict[str, Tuple[Msg, str]]) -> Tuple[Dict[str, Msg], List[str]]:
    """CvRDT union of {id: (Msg, keyhash)} payloads.

    Returns (accepted, forks):
      accepted = {id: Msg} for every id that agreed across all replicas that hold it
      forks    = sorted ids that DISAGREED (same id, >1 distinct keyhash) — quarantined,
                 never silently resolved. That detection is the whole point.
    Commutative + associative + idempotent: the result depends only on the union of
    inputs, not their order or multiplicity.
    """
    seen: Dict[str, Dict[str, Msg]] = {}     # id -> {keyhash: Msg}
    for p in payloads:
        for mid, (m, kh) in p.items():
            seen.setdefault(mid, {})[kh] = m
    accepted: Dict[str, Msg] = {}
    forks: List[str] = []
    for mid, variants in seen.items():
        if len(variants) == 1:
            accepted[mid] = next(iter(variants.values()))
        else:
            forks.append(mid)                # equivocation: one id, many bodies
    return accepted, sorted(forks)


# ---- the deterministic linearization: set -> ordered substrate --------------
def linearize(msgs: Dict[str, Msg]) -> List[Msg]:
    """Total order of a message SET, a PURE FUNCTION of the set (this is why nodes
    converge). Causal depth = 1 + max(depth(ref)); any ref strictly increases depth,
    so sorting by (depth, id) puts every ref before the message that needs it and is
    fully deterministic. Messages whose refs are not all present are NOT materialized
    (causal delivery, D2) — they wait until the refs arrive.

    Refs pointing outside the set are treated as not-yet-delivered: the message and
    everything causally after it are held back, never linearized with a dangling ref.
    """
    depth: Dict[str, int] = {}
    deliverable: Dict[str, Msg] = {}

    def resolve(mid: str, stack: set) -> int:
        """Longest-path depth; -1 means 'not deliverable' (a ref is missing/looping)."""
        if mid in depth:
            return depth[mid]
        m = msgs.get(mid)
        if m is None:
            return -1                        # ref outside the delivered set
        if mid in stack:
            return -1                        # defensive: a cycle is undeliverable
        stack.add(mid)
        d = 0
        for r in m.refs:
            rd = resolve(r, stack)
            if rd < 0:
                stack.discard(mid)
                return -1                    # a dependency isn't deliverable -> nor is this
            d = max(d, rd + 1)
        stack.discard(mid)
        depth[mid] = d
        deliverable[mid] = m
        return d

    for mid in msgs:
        resolve(mid, set())
    # deterministic: (causal depth, id). Any ref has strictly smaller depth -> precedes.
    return [deliverable[mid] for mid in sorted(deliverable, key=lambda i: (depth[i], i))]


def substrate_hash(S: List[Msg]) -> str:
    """A content hash of a materialized substrate — the thing every node must match."""
    return sha(canon(substrate_key(S)))
