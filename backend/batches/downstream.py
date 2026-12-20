"""Downstream processing, the yield cascade, final product QC, the release gate and the traceability chain.

All quantities are GRAMS OF PRODUCT, so a step yield above 100 % is physically impossible and refused. The cascade starts from what the
fermenter holds (frozen titre x working volume) and shows what is left after each recorded step; nothing is estimated or filled in.
"""

from __future__ import annotations

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from . import science


class StepKind(models.TextChoices):
    HARVEST = "harvest", "Harvest"
    SEPARATION = "separation", "Separation"
    PURIFICATION = "purification", "Purification"
    FORMULATION = "formulation", "Formulation and packaging"


ORDER = [k.value for k in StepKind]
LABELS = {k.value: k.label for k in StepKind}


class DownstreamStep(models.Model):
    batch = models.ForeignKey("batches.Batch", on_delete=models.CASCADE, related_name="downstream_steps")
    kind = models.CharField(max_length=14, choices=StepKind.choices)
    input_g = models.FloatField(validators=[MinValueValidator(0.001), MaxValueValidator(1e9)], help_text="g of product entering the step")
    output_g = models.FloatField(validators=[MinValueValidator(0), MaxValueValidator(1e9)], help_text="g of product leaving the step")
    note = models.CharField(max_length=300, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    recorded_by_name = models.CharField(max_length=254, blank=True)
    recorded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["batch", "kind"], name="one_downstream_step_per_kind")]

    @property
    def yield_pct(self) -> float:
        """Calculated, never typed in: output / input x 100."""
        return round(100.0 * self.output_g / self.input_g, 2)


class ProductQC(models.Model):
    """Final product QC (purity, potency), entered by QC before release."""

    batch = models.OneToOneField("batches.Batch", on_delete=models.CASCADE, related_name="product_qc")
    purity_pct = models.FloatField(validators=[MinValueValidator(0), MaxValueValidator(100)])
    potency_value = models.FloatField(validators=[MinValueValidator(0)])
    potency_unit = models.CharField(max_length=20, default="IU/mg")
    notes = models.CharField(max_length=300, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    recorded_by_name = models.CharField(max_length=254, blank=True)
    recorded_at = models.DateTimeField(default=timezone.now)


def fermentation_quantity(batch) -> dict:
    """What the fermenter holds at the end of the run: frozen titre x working volume (None when the titre is not known)."""
    titre = science.batch_kpis(batch).get("titre")
    vol = batch.volume_liters
    qty = round(titre * vol, 3) if titre is not None and vol else None
    return {"titre_g_l": titre, "volume_l": vol, "quantity_g": qty}


def cascade(batch) -> dict:
    ferm = fermentation_quantity(batch)
    rec = {s.kind: s for s in batch.downstream_steps.all()}
    steps = []
    for k in ORDER:
        s = rec.get(k)
        steps.append({"kind": k, "label": LABELS[k], "recorded": s is not None,
                      "input_g": s.input_g if s else None, "output_g": s.output_g if s else None, "yield_pct": s.yield_pct if s else None,
                      "note": s.note if s else "", "operator": (s.recorded_by_name or "") if s else "", "recorded_at": s.recorded_at if s else None})
    start = ferm["quantity_g"]
    stages = [{"label": "Fermentation", "quantity_g": start, "pct_of_start": 100.0 if start else None}]
    for st in steps:
        if st["recorded"]:
            stages.append({"label": st["label"], "quantity_g": st["output_g"],
                           "pct_of_start": round(100.0 * st["output_g"] / start, 2) if start else None})
    last = next((st for st in reversed(steps) if st["recorded"]), None)
    complete = all(st["recorded"] for st in steps)
    return {
        "fermentation": ferm, "steps": steps, "stages": stages, "complete": complete,
        # overall recovery = what ends up packaged / what the fermenter held; only when both ends are known, otherwise null
        "overall_recovery_pct": round(100.0 * last["output_g"] / start, 2) if complete and start and last else None,
        "recovery_so_far_pct": round(100.0 * last["output_g"] / start, 2) if last and start else None,
        "final_product_g": steps[-1]["output_g"] if steps[-1]["recorded"] else None,
    }


def release_blockers(batch) -> list[str]:
    """Why the batch cannot be released yet, in plain words (the release gate)."""
    out = []
    open_samples = [s for s in batch.samples.all() if not (s.qc_verified or s.qc_rejected)]
    if open_samples:
        times = ", ".join(f"{s.time_h:g} h" for s in open_samples[:6]) + (" ..." if len(open_samples) > 6 else "")
        out.append(f"{len(open_samples)} sample(s) neither QC verified nor rejected with a reason (t = {times})")
    missing = [LABELS[k] for k in ORDER if not batch.downstream_steps.filter(kind=k).exists()]
    if missing:
        out.append("downstream step(s) not recorded: " + ", ".join(missing))
    try:
        batch.product_qc
    except ProductQC.DoesNotExist:
        out.append("final product QC (purity, potency) not entered")
    return out


def _ref(kind, **kw):
    return {"kind": kind, **kw}


def genealogy(batch, limit: int = 10) -> list[dict]:
    """Seed ancestry: parent batch of the seed train, its parent, ... (cycles and depth are guarded)."""
    chain, seen, cur = [], {batch.pk}, batch
    for _ in range(limit):
        try:
            seed = cur.seed_train
        except models.ObjectDoesNotExist:
            break
        parent = seed.parent_batch
        if parent is None or parent.pk in seen:
            break
        chain.append({"batch_id": parent.pk, "batch_code": parent.batch_code, "name": parent.name, "status": parent.status})
        seen.add(parent.pk)
        cur = parent
    return chain


def trace(batch) -> dict:
    """final product -> downstream run -> batch -> seed -> media lots -> strain. Every node carries a `ref` the apps turn into a link."""
    from .models import Batch
    from .upstream import MediaComponent, StrainReference

    casc = cascade(batch)
    try:
        pq = batch.product_qc
        product = {"purity_pct": pq.purity_pct, "potency": f"{pq.potency_value:g} {pq.potency_unit}", "entered_by": pq.recorded_by_name,
                   "recorded_at": pq.recorded_at}
    except ProductQC.DoesNotExist:
        product = None
    nodes = [
        {"type": "product", "label": "Final product", "ref": _ref("batch", batch_id=batch.id, tab="downstream"), "final_product_g": casc["final_product_g"],
         "qc": product, "released": batch.status == "released", "released_by": getattr(batch, "released_by_name", ""),
         "released_at": getattr(batch, "released_at", None)},
        {"type": "downstream", "label": "Downstream run", "ref": _ref("batch", batch_id=batch.id, tab="downstream"),
         "steps": [{"label": s["label"], "yield_pct": s["yield_pct"], "operator": s["operator"]} for s in casc["steps"] if s["recorded"]],
         "overall_recovery_pct": casc["overall_recovery_pct"]},
        {"type": "batch", "label": "Fermentation batch", "ref": _ref("batch", batch_id=batch.id, tab="overview"), "batch_code": batch.batch_code,
         "name": batch.name, "organism": batch.organism, "status": batch.status},
    ]
    try:
        seed = batch.seed_train
        parent = seed.parent_batch
        nodes.append({"type": "seed", "label": "Seed", "ref": _ref("batch", batch_id=parent.id, tab="overview") if parent else _ref("seed", value=seed.seed_id),
                      "seed_id": seed.seed_id, "parent_batch": {"batch_id": parent.id, "batch_code": parent.batch_code} if parent else None,
                      "inoculum_volume_ml": seed.inoculum_volume_ml, "od600": seed.od600, "age_hours": seed.age_hours,
                      "genealogy": genealogy(batch)})
    except models.ObjectDoesNotExist:
        nodes.append({"type": "seed", "label": "Seed", "ref": None, "missing": True})
    try:
        media = batch.media
        lots = []
        for c in media.components.all():
            others = (Batch.objects.filter(media__components__lot_number=c.lot_number).exclude(pk=batch.pk).values_list("batch_code", flat=True).distinct())
            lots.append({"component": c.name, "lot_number": c.lot_number, "quantity": c.quantity, "unit": c.unit,
                         "ref": _ref("lot", value=c.lot_number), "also_used_in": list(others)})
        nodes.append({"type": "media", "label": "Media lots", "ref": _ref("batch", batch_id=batch.id, tab="upstream"), "medium": media.medium_name, "lots": lots})
    except models.ObjectDoesNotExist:
        nodes.append({"type": "media", "label": "Media lots", "ref": None, "missing": True})
    try:
        st = batch.strain_ref
        others = StrainReference.objects.filter(cell_bank_id=st.cell_bank_id).exclude(batch=batch).values_list("batch__batch_code", flat=True)
        nodes.append({"type": "strain", "label": "Strain", "ref": _ref("cellbank", value=st.cell_bank_id), "cell_bank_id": st.cell_bank_id,
                      "passage_number": st.passage_number, "also_used_in": list(others)})
    except models.ObjectDoesNotExist:
        nodes.append({"type": "strain", "label": "Strain", "ref": None, "missing": True})
    _ = MediaComponent
    return {"batch_id": batch.id, "batch_code": batch.batch_code, "chain": nodes, "cascade": {k: casc[k] for k in ("stages", "overall_recovery_pct", "complete")}}
