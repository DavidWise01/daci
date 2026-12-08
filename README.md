# DACI — Distributed ACI, the third brother

The ESKIMO BROTHERS stack named three brothers and built two. **HACI** is the
human skin (Markdown, the document); **MACI** is the machine skin (JSON, the
message); and [Continuity](https://github.com/DavidWise01/continuity) proved they
are two faithful **exits of one validated substrate** — nothing crosses except
through the one object.

**DACI** is the reserved third brother, now built: that same substrate
**replicated across N nodes with no coordinator**, converged not by a consensus
round but **by construction**.

```
CONTINUITY:  skin_a  →  SUBSTRATE  →  skin_b      (one node, two skins)
DACI:        node_i  ⇄  gossip  ⇄  node_j          (N nodes, one substrate, converged)
```

## Why it converges — by construction

1. **The payload is a grow-only set** `{id → message}`. Merging two nodes is set
   union: commutative, associative, idempotent (a CvRDT). Gossip order, duplicates,
   re-sends — none of it changes the union.
2. **The order is a pure function of the set.** The substrate is the causal
   topological sort: each message's depth is `1 + max(depth(ref))`, and messages
   sort by `(depth, id)`. A reference always has strictly smaller depth, so it
   always lands first; the tiebreak is total.

Same set in → same substrate out, on every node. Strong Eventual Consistency falls
out of (1)+(2) — no vector clocks, no leader, no voting round.

## The seven properties

| | | |
|---|---|---|
| **D1** | Local-valid | every node's materialized substrate passes the validator |
| **D2** | Causal delivery | a message waits until all its refs arrive; no dangling ref shows |
| **D3** | Convergence (SEC) | same set, any delivery orders → one identical hash |
| **D4** | Idempotent | re-delivering a message changes nothing |
| **D5** | Authority preserved | an authority-exceeding write is refused at the node door |
| **D6** | Partition-heal | disjoint halves accepted apart, then synced, converge to the whole |
| **D7** | Equivocation-detect | one id / two bodies → quarantined as a fork, never merged blind |

Equivocation quarantine is itself a grow-only set, so a detected fork **propagates**
through gossip and stays suppressed on every node — not just the two that first
collided. (A 3-node test surfaced that: a 2-party fork could otherwise be re-introduced
by a third replica still holding a version.)

## ACI Core declarations

The ACI registry (github.com/DavidWise01/aci, `standard/registry`) lists DACI as SPECIFIED and asks
each member to declare how it meets the five ACI Core principles. Two were missing; all five are here.

| Principle | How DACI meets it |
|---|---|
| **determinism** | The substrate order is a pure function of the message set: causal depth, then id. Same set in, same substrate out, on every node (*Why it converges*). |
| **attribution** | Every message carries `from`; the repository carries `.attribution` and the colophon below. |
| **intentEvidence** | Intent and evidence are different roles, never one role with a flag. Intent (`COMMAND`, `DECISION`, `DELEGATE`) requires `sovereign` or `delegated` authority; `EVIDENCE` is open to every authority level but can never stand as a command. The lattice (`ROLE_MIN_AUTHORITY` in `daci/substrate.py`) is enforced at the node door (`daci/node.py`), so a message that breaks it never enters the replicated set (D5). References are explicit and may only point backwards, so evidence cited by a decision always precedes it. |
| **compat** | DACI's message is a strict subset of the MACI v0.2 envelope: `id`, `from`, `role`, `authority`, `content`, `refs`. A MACI v0.2 message maps into DACI by dropping `maci`, `ts` and `meta`; the reverse needs `maci` and an RFC 3339 `ts` added. DACI does not accept MACI's `DOCUMENT` or `KEYRING` roles and does not verify signatures (MACI v0.3 and later), so a signed MACI stream must be verified before it is handed to a DACI node. |
| **anchor** | `run_daci.py` prints one reproducible hash of the converged substrate; the `daci.dlw` chain records the build. |

These two new rows (intentEvidence and compat) were written from reading the code in `daci/substrate.py` and `daci/node.py`. Neither the suite nor the mapping was run while writing them.

## Run it

```
python run_daci.py
```

Runs the seven-property suite (curated + 2000 seeded-fuzz substrates), the brutal
BSS auditor (reorder · duplicate · partition · equivocation · authority), and the
teeth (disable a guard, its probe must flip to failure). Prints one verdict and a
reproducible hash; exit 0 iff the third brother converges. Verified clean across
seeds 0–19.

```
daci/substrate.py   the validated substrate (reused verbatim from Continuity)
daci/merge.py       CvRDT union + deterministic causal linearization + equivocation detect
daci/node.py        one replica: accept (authority-guarded), sync (gossip), materialize
daci/suite.py       the seven properties, curated + seeded fuzz
daci/brutal.py      the BSS auditor + teeth (mutation-tested non-vacuity)
run_daci.py         the runner
```

## Honest colophon

The substrate and its validator are David Lee Wise's, reused verbatim from
Continuity; the three-artifact + teeth discipline is the Duality Engine's. The
**distributed convergence core** — the CvRDT merge, the deterministic
linearization, causal delivery, equivocation detection, and the suite — was built
onto the domain this session, at David's invitation, in the domain's own idiom.

Strong Eventual Consistency here is **proven by construction** and **demonstrated by
a running engine** — not a formal machine-checked proof, and not a networked
deployment: it is a single-process simulation of N nodes, seeded and reproducible.
Equivocation detection quarantines a fork; it does not adjudicate which body is true
(that is an authority question, upstream). Defensive publication — prior art, not a
patent.

David Lee Wise / ROOT0 · with Claude · CC-BY-ND-4.0
