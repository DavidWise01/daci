"""
THE NODE — one replica of the distributed substrate.

A node accepts messages locally (gossip, user input, its own authorship), keeps a
grow-only CvRDT payload, and materializes a substrate on demand via the pure
linearization. Nodes converge by exchanging payloads (`sync`) — no coordinator.

Local acceptance is guarded by the SAME substrate rules Continuity validated: a
message whose (role, authority) violates the lattice is rejected AT THE NODE, so a
bad message never enters the replicated set. That is D5 (authority preserved under
replication) enforced at the door, not patched after merge.
"""
from typing import Dict, List, Tuple, Optional
from .substrate import Msg, validate, substrate_key, ROLE_MIN_AUTHORITY, ROLES, AUTHORITY
from .merge import key_of, merge_sets, linearize, substrate_hash


def _local_ok(m: Msg) -> Optional[str]:
    """Node-local admission check (no refs needed — refs are resolved by delivery).
    Rejects the violations that are intrinsic to a single message."""
    if m.role not in ROLES:
        return f"INVALID_ROLE:{m.role}"
    if m.authority not in AUTHORITY:
        return f"INVALID_AUTHORITY:{m.authority}"
    if not m.content:
        return f"EMPTY_CONTENT:{m.id}"
    if m.role in ROLE_MIN_AUTHORITY and m.authority not in ROLE_MIN_AUTHORITY[m.role]:
        return f"AUTHORITY_EXCEEDED:{m.id}:{m.role}/{m.authority}"
    return None


class Node:
    def __init__(self, name: str):
        self.name = name
        self.payload: Dict[str, Tuple[Msg, str]] = {}   # id -> (Msg, keyhash) : the CvRDT
        self.forks: set = set()                         # quarantined ids — a grow-only set (also a CvRDT)
        self.rejected: List[str] = []                   # admission-refused messages

    def _quarantine(self, mid: str) -> None:
        """Mark an id as forked forever. Quarantine is monotone: once any node sees the
        equivocation it is never un-seen, and it propagates through gossip like any other
        grow-only value — so the fork stays suppressed on EVERY node, not just the two
        that first collided. (The fix a 3-node gossip test surfaced: a 2-party fork could
        otherwise be 'healed' back by a third replica still holding a version.)"""
        self.forks.add(mid)
        self.payload.pop(mid, None)                     # a quarantined id never materializes

    # ---- local authorship / acceptance -------------------------------------
    def accept(self, m: Msg) -> Optional[str]:
        """Admit a message to this replica. Returns an error code, or None on success.
        Idempotent for an identical (id,key); an id arriving with a DIFFERENT body is
        quarantined and not silently overwritten. A once-forked id stays refused."""
        err = _local_ok(m)
        if err:
            self.rejected.append(err)
            return err
        if m.id in self.forks:
            return f"EQUIVOCATION:{m.id}"               # already known-forked -> stays out
        kh = key_of(m)
        prev = self.payload.get(m.id)
        if prev and prev[1] != kh:
            self._quarantine(m.id)                      # equivocation seen locally
            return f"EQUIVOCATION:{m.id}"
        self.payload[m.id] = (m, kh)
        return None

    # ---- convergence -------------------------------------------------------
    def sync(self, other: "Node") -> None:
        """Exchange payloads AND quarantine sets with another node (bidirectional gossip).
        Both are grow-only, so after syncing the same peer set both nodes hold the same
        union of messages and the same union of forks -> they materialize identically."""
        merged, forks = merge_sets(self.payload, other.payload)
        q_union = self.forks | other.forks | set(forks)     # quarantine is a CvRDT too
        for n in (self, other):
            n.payload = {mid: (m, key_of(m)) for mid, m in merged.items() if mid not in q_union}
            n.forks = set(q_union)

    # ---- the materialized view --------------------------------------------
    def substrate(self) -> List[Msg]:
        """The node's current substrate: causal linearization of its delivered set,
        with quarantined ids excluded. Messages missing a ref are held back (causal
        delivery), never shown dangling."""
        accepted = {mid: m for mid, (m, _) in self.payload.items() if mid not in self.forks}
        return linearize(accepted)

    def hash(self) -> str:
        return substrate_hash(self.substrate())

    def local_valid(self) -> List[str]:
        """D1: the materialized substrate must pass the Continuity substrate validator."""
        return validate(self.substrate())

    def pending(self) -> List[str]:
        """Ids accepted but not yet materializable (a ref hasn't arrived) — the honest
        'in flight' set; they surface, they are never dropped."""
        mat = {m.id for m in self.substrate()}
        return sorted(mid for mid in self.payload if mid not in mat)


def converged(nodes: List[Node]) -> bool:
    """SEC check: all nodes materialize the byte-identical substrate."""
    hashes = {n.hash() for n in nodes}
    return len(hashes) == 1
