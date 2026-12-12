"""Time allowances of the heuristics, as fractions of one run's budget.

Until 11/12/2026 each allowance was ``min(cap_seconds, share * budget)``. The
absolute caps were the binding term at the 5 s reference budget, so behaviour
changed with the budget and with machine speed (docs/review.md, section 3.1).
Each fraction below equals the old allowance at 5 s: 5 s runs keep their
behaviour and other budgets scale proportionally.

``SCALE`` multiplies every fraction at once; only the sensitivity study sets it.
The frozen baseline ``hybrid_v2`` keeps its own absolute caps.
"""
from __future__ import annotations

SCALE = 1.0

INIT = 0.20         # initial greedy portfolio (its first order always completes)   1.00 s at 5 s
POP_INIT = 0.30     # Memetic population construction                              1.50 s
FIRST_LOCAL = 0.07  # first local search after construction                         0.35 s
AUGMENT = 0.06      # Tabu-GLS initial teacher-augmentation pass                     0.30 s
STEP = 0.05         # one ILS step / Tabu episode / Memetic generation (>= 20 a run) 0.25 s
POLISH = 0.04       # Memetic polish of an initial individual                        0.20 s
PERTURB = 0.035     # Tabu-GLS penalty perturbation and repair                       0.175 s
MOVE = 0.03         # one SA move                                                    0.15 s
REFILL = 0.02       # Memetic top-up / diversification repair                        0.10 s
REPAIR = 0.01       # repair after a Tabu-GLS duration trade                          0.05 s


def share(seconds: float, fraction: float) -> float:
    """Seconds allotted to a phase of a run with total budget ``seconds``."""
    return SCALE * fraction * max(0.0, seconds)
