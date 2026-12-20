"""The batch lifecycle: Planned -> Prepared -> Running -> Completed -> Downstream -> Released.

Every status change goes through `check_transition`, on the server, for every client (web, Flutter, Kotlin, API):
  1. the step must exist in TRANSITIONS (no skipping ahead, no going back except the listed reopen steps),
  2. the user must hold the permission that step needs,
  3. the gates for the step must be met (e.g. the upstream records exist before a batch starts).
Paused and Aborted are side states of the run. The stored value "active" is displayed as "Running".
"""

from __future__ import annotations

from core.permission_codes import PERMISSIONS
from core.permissions import has_code
from rest_framework.exceptions import PermissionDenied, ValidationError

from .models import BatchStatus as S

# the path shown as a progress stepper (Paused/Aborted are side states and shown as a flag on the current step)
STEPPER = [S.PLANNED, S.PREPARED, S.ACTIVE, S.COMPLETED, S.DOWNSTREAM, S.RELEASED]

# (from, to) -> permission code that step needs
TRANSITIONS: dict[tuple[str, str], str] = {
    (S.PLANNED, S.PREPARED): "batch.operate",       # the upstream checklist is complete
    (S.PREPARED, S.PLANNED): "batch.operate",       # step back, e.g. a record has to be redone
    (S.PLANNED, S.ACTIVE): "batch.operate",         # shortcut for older clients: same gate as Prepared, then start
    (S.PREPARED, S.ACTIVE): "batch.operate",        # Start
    (S.ACTIVE, S.PAUSED): "batch.operate",
    (S.PAUSED, S.ACTIVE): "batch.operate",
    (S.PLANNED, S.ABORTED): "batch.operate",
    (S.PREPARED, S.ABORTED): "batch.operate",
    (S.ACTIVE, S.ABORTED): "batch.operate",
    (S.PAUSED, S.ABORTED): "batch.operate",
    (S.ACTIVE, S.COMPLETED): "batch.complete",
    (S.PAUSED, S.COMPLETED): "batch.complete",
    (S.COMPLETED, S.DOWNSTREAM): "downstream.record",
    (S.DOWNSTREAM, S.RELEASED): "batch.release",    # QC sign-off
    (S.COMPLETED, S.ACTIVE): "batch.reopen",        # reopen (Admin)
    (S.DOWNSTREAM, S.COMPLETED): "batch.reopen",    # reopen (Admin); a Released batch is final
}

LABELS = {s.value: s.label for s in S}


def unmet_gates(batch, to: str) -> list[str]:
    """Plain-words reasons why `batch` cannot move to `to` yet (empty list: it can)."""
    reasons: list[str] = []
    for gate in _GATES.get(to, ()):
        reasons.extend(gate(batch))
    return reasons


def _upstream_gate(batch) -> list[str]:
    """Prepared and Running (from Planned/Prepared) need the upstream records. Resuming from Paused or a reopen does not."""
    if batch.status not in (S.PLANNED, S.PREPARED):
        return []
    from . import upstream
    return upstream.missing(batch)


def _release_gate(batch) -> list[str]:
    from . import downstream
    return downstream.release_blockers(batch)


# status -> list of gate functions(batch) -> list[str]
_GATES: dict[str, list] = {S.PREPARED: [_upstream_gate], S.ACTIVE: [_upstream_gate], S.RELEASED: [_release_gate]}


def check_transition(user, batch, to: str) -> None:
    """Raise ValidationError (400, with the reasons) for an illegal or gated step, PermissionDenied (403) without the right."""
    frm = batch.status
    code = TRANSITIONS.get((frm, to))
    # Who may never take a step into `to` is told so (403) before anything about the batch's state is revealed (400).
    into = {c for (f, t), c in TRANSITIONS.items() if t == to}
    if into and not any(has_code(user, c) for c in into):
        raise PermissionDenied(f"You do not have permission: {PERMISSIONS[sorted(into)[0]]} ({sorted(into)[0]}).")
    if code is None:
        raise ValidationError({"status": [f"A batch cannot go from {LABELS.get(frm, frm)} to {LABELS.get(to, to)}."]})
    if not has_code(user, code):
        raise PermissionDenied(f"You do not have permission: {PERMISSIONS[code]} ({code}).")
    reasons = unmet_gates(batch, to)
    if reasons:
        raise ValidationError({"status": [f"Cannot move to {LABELS.get(to, to)} yet: " + "; ".join(reasons)], "blocked_by": reasons})


def describe(batch, user) -> dict:
    """What the apps draw: the stepper, where the batch is, and for each possible next step: allowed for me? blocked by what?"""
    nxt = []
    for (frm, to), code in TRANSITIONS.items():
        if frm != batch.status:
            continue
        nxt.append({"to": to, "label": LABELS[to], "permission": code, "permitted": has_code(user, code),
                    "blocked_by": unmet_gates(batch, to), "reopen": code == "batch.reopen"})
    return {
        "status": batch.status, "label": LABELS.get(batch.status, batch.status),
        "steps": [{"status": s.value, "label": LABELS[s.value]} for s in STEPPER],
        "step_index": STEPPER.index(batch.status) if batch.status in STEPPER else None,
        "side_state": batch.status if batch.status in (S.PAUSED, S.ABORTED) else None,
        "next": nxt,
    }
