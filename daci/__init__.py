"""DACI — Distributed ACI, the third brother: the validated substrate, replicated
across N nodes with no coordinator, converged by construction (a CvRDT set + a
deterministic causal linearization). Reuses Continuity's substrate verbatim."""
from .substrate import Msg
from .node import Node, converged
from .merge import merge_sets, linearize, substrate_hash, key_of
