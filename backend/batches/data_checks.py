"""Physical sanity checks for lab samples (read-only: nothing here changes data).

Rules for a batch-mode run (constant volume, nothing added): substrate can only fall, and the product formed cannot exceed the
substrate consumed (Yp/s <= 1 g/g). A sample that breaks them is almost certainly a typing slip or a mix-up of units, and it makes
Yp/s and the other yield KPIs blank ("check data").
"""
from batches.models import Batch, BatchMode

SUBSTRATE_TOLERANCE = 1.0   # g/L of analytical noise allowed (the seeded demo series carries up to about 0.6 g/L of noise)


def impossible_samples(batch: Batch) -> list[dict]:
    """Samples of `batch` that cannot be real, each with the reason. Fed-batch runs are skipped (substrate may rise when fed)."""
    if batch.mode != BatchMode.BATCH:
        return []
    rows = [s for s in batch.samples.order_by("time_h", "id") if s.substrate_g_l is not None]
    if not rows:
        return []
    first = rows[0]
    found = []
    lowest_so_far = first.substrate_g_l
    for s in rows[1:]:
        why = []
        if s.substrate_g_l > first.substrate_g_l + SUBSTRATE_TOLERANCE:
            why.append(f"substrate {s.substrate_g_l:g} g/L is above the starting {first.substrate_g_l:g} g/L")
        elif s.substrate_g_l > lowest_so_far + SUBSTRATE_TOLERANCE:
            why.append(f"substrate rises from {lowest_so_far:g} to {s.substrate_g_l:g} g/L")
        if s.product_g_l is not None and first.product_g_l is not None:
            consumed = first.substrate_g_l - min(lowest_so_far, s.substrate_g_l)
            if s.product_g_l - first.product_g_l > consumed + SUBSTRATE_TOLERANCE:
                why.append(f"product rose by {s.product_g_l - first.product_g_l:g} g/L but only {consumed:g} g/L substrate was consumed")
        if why:
            found.append({"sample_id": s.pk, "time_h": s.time_h, "reasons": why})
        lowest_so_far = min(lowest_so_far, s.substrate_g_l)
    return found
