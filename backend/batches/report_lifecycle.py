"""Report sections for the batch lifecycle: upstream records, downstream cascade, final product QC / release, traceability.

Only recorded data is shown; anything not recorded says so. Called from report.build_report with its styles and helpers.
"""

from __future__ import annotations

from xml.sax.saxutils import escape

from matplotlib.figure import Figure
from reportlab.lib.units import mm

from . import downstream


def _cascade_chart(stages):
    from .report import NAVY, TEAL, _image, _png

    fig = Figure(figsize=(7.2, 2.4))
    ax = fig.subplots()
    labels = [s["label"].replace("Formulation and packaging", "Formulation") for s in stages]
    vals = [s["quantity_g"] or 0 for s in stages]
    bars = ax.bar(labels, vals, color=[NAVY.hexval().replace("0x", "#")] + [TEAL.hexval().replace("0x", "#")] * (len(vals) - 1))
    for b, s in zip(bars, stages):
        pct = s["pct_of_start"]
        ax.annotate(f"{s['quantity_g']:g} g" + (f"\n{pct:g} %" if pct is not None else ""), (b.get_x() + b.get_width() / 2, b.get_height()),
                    ha="center", va="bottom", fontsize=7)
    ax.set_ylabel("product (g)", fontsize=8)
    ax.tick_params(labelsize=7)
    ax.set_ylim(0, max(vals + [1]) * 1.3)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return _image(_png(fig), width_mm=150)


def sections(batch, P, h2, note, body, table, start_no: int = 9) -> list:
    from .report import _utc

    out = []
    n = start_no
    sp = lambda: None  # noqa: E731

    # ---- upstream
    out.append(P(f"{n}. Upstream records", h2)); n += 1
    from . import upstream
    gaps = upstream.missing(batch)
    rows = []
    try:
        m = batch.media
        rows.append(["Medium", f"{m.medium_name}: " + "; ".join(f"{c.name} {c.quantity:g} {c.unit} (lot {c.lot_number})" for c in m.components.all())])
    except Exception:  # noqa: BLE001
        rows.append(["Medium", "not recorded"])
    try:
        s = batch.sterilisation
        rows.append(["Sterilisation", f"{s.temperature_c:g} °C for {s.hold_minutes:g} min, F0 {s.f0_value:g} min ({s.f0_source}), {_utc(s.sterilised_at)}, {escape(s.recorded_by.full_name or s.recorded_by.email) if s.recorded_by else ''}"])
    except Exception:  # noqa: BLE001
        rows.append(["Sterilisation", "not recorded"])
    try:
        sd = batch.seed_train
        origin = f"parent batch {sd.parent_batch.batch_code}" if sd.parent_batch else f"seed ID {sd.seed_id}"
        rows.append(["Seed train", f"{origin}; inoculum {sd.inoculum_volume_ml:g} mL, OD600 {sd.od600:g}, age {sd.age_hours:g} h"])
    except Exception:  # noqa: BLE001
        rows.append(["Seed train", "not recorded"])
    cal = list(batch.calibrations.all())
    rows.append(["Probe calibration", "; ".join(f"{c.get_probe_display()}: buffers {c.buffer_low:g} / {c.buffer_high:g} on {c.calibrated_on:%Y-%m-%d}" for c in cal) or "not recorded"])
    try:
        st = batch.strain_ref
        rows.append(["Strain", f"cell bank {st.cell_bank_id}, passage {st.passage_number}"])
    except Exception:  # noqa: BLE001
        rows.append(["Strain", "not recorded"])
    out.append(table([[P(f"<b>{a}</b>"), P(escape(b))] for a, b in rows], [35 * mm, 145 * mm], header=False))
    if gaps:
        out.append(P("Checklist incomplete: " + escape("; ".join(gaps)), note))

    # ---- downstream
    c = downstream.cascade(batch)
    out.append(P(f"{n}. Downstream processing and yield cascade", h2)); n += 1
    f = c["fermentation"]
    if f["quantity_g"] is None:
        out.append(P("The fermentation quantity is not known (no product titre or working volume recorded), so recovery percentages cannot be given.", note))
    else:
        out.append(P(f"Fermentation: titre {f['titre_g_l']:g} g/L × {f['volume_l']:g} L = <b>{f['quantity_g']:g} g</b> of product.", body))
    rows = [["Step", "Input (g)", "Output (g)", "Step yield", "Operator", "Recorded"]]
    for s in c["steps"]:
        rows.append([s["label"]] + ([f"{s['input_g']:g}", f"{s['output_g']:g}", f"{s['yield_pct']:g} %", s["operator"] or "–", _utc(s["recorded_at"])]
                                    if s["recorded"] else ["–", "–", "not recorded", "–", "–"]))
    out.append(table([r if i == 0 else [P(escape(str(x))) for x in r] for i, r in enumerate(rows)], [42 * mm, 20 * mm, 20 * mm, 22 * mm, 40 * mm, 36 * mm]))
    if len(c["stages"]) > 1 and f["quantity_g"]:
        out.append(_cascade_chart(c["stages"]))
    if c["overall_recovery_pct"] is not None:
        out.append(P(f"Overall recovery: <b>{c['overall_recovery_pct']:g} %</b> ({c['final_product_g']:g} g packaged of {f['quantity_g']:g} g in the fermenter).", body))
    else:
        out.append(P("Overall recovery: not available until every downstream step is recorded" + (f" (so far {c['recovery_so_far_pct']:g} % of the fermentation quantity)." if c["recovery_so_far_pct"] is not None else "."), note))

    # ---- product QC and release
    out.append(P(f"{n}. Final product QC and release", h2)); n += 1
    try:
        pq = batch.product_qc
        out.append(P(f"Purity <b>{pq.purity_pct:g} %</b> · potency <b>{pq.potency_value:g} {escape(pq.potency_unit)}</b> · entered by {escape(pq.recorded_by_name or '–')} on {_utc(pq.recorded_at)}.", body))
    except Exception:  # noqa: BLE001
        out.append(P("Final product QC (purity, potency) has not been entered.", note))
    samples = list(batch.samples.all())
    ver = sum(1 for s in samples if s.qc_verified)
    rej = [s for s in samples if s.qc_rejected]
    out.append(P(f"Samples: {len(samples)} · decided by QC: verified {ver}, rejected {len(rej)} · undecided {len(samples) - ver - len(rej)}.", body))
    for s in rej:
        out.append(P(f"• t = {s.time_h:g} h rejected by {escape(s.qc_rejected_by_name or '–')}: {escape(s.qc_reject_reason)}", note))
    if batch.status == "released":
        out.append(P(f"<b>RELEASED</b> by {escape(batch.released_by_name or '–')} on {_utc(batch.released_at)}.", body))
    else:
        blockers = downstream.release_blockers(batch) if batch.status in ("completed", "downstream") else []
        out.append(P("<b>NOT RELEASED</b>. This report is a draft until QC releases the batch." + (" Open: " + escape("; ".join(blockers)) if blockers else ""), body))

    # ---- traceability
    t = downstream.trace(batch)
    out.append(P(f"{n}. Traceability", h2)); n += 1
    out.append(P("Chain: final product, downstream run, fermentation batch, seed, media lots, strain (each comes from the next).", note))
    rows = [["Link", "Detail"]]
    for node in t["chain"]:
        k = node["type"]
        if node.get("missing"):
            rows.append([node["label"], "not recorded"])
        elif k == "product":
            rows.append([node["label"], (f"{node['final_product_g']:g} g packaged" if node["final_product_g"] is not None else "no packaged quantity yet")
                         + (f"; purity {node['qc']['purity_pct']:g} %, potency {node['qc']['potency']}" if node["qc"] else "; product QC not entered")])
        elif k == "downstream":
            rows.append([node["label"], ", ".join(f"{s['label']} {s['yield_pct']:g} %" for s in node["steps"]) or "no step recorded"])
        elif k == "batch":
            rows.append([node["label"], f"{node['batch_code']} · {node['name']} · {node['organism']} · {node['status']}"])
        elif k == "seed":
            gen = " from ".join(g["batch_code"] for g in node["genealogy"])
            rows.append([node["label"], (f"parent batch {node['parent_batch']['batch_code']}" if node["parent_batch"] else f"seed ID {node['seed_id']}") + (f" (lineage: {gen})" if gen else "")])
        elif k == "media":
            rows.append([node["label"], "; ".join(f"{l['component']} lot {l['lot_number']}" + (f" (also in {', '.join(l['also_used_in'])})" if l["also_used_in"] else "") for l in node["lots"])])
        elif k == "strain":
            rows.append([node["label"], f"cell bank {node['cell_bank_id']}, passage {node['passage_number']}" + (f" (also in {', '.join(node['also_used_in'])})" if node["also_used_in"] else "")])
    out.append(table([r if i == 0 else [P(escape(str(x))) for x in r] for i, r in enumerate(rows)], [38 * mm, 142 * mm]))
    _ = sp
    return out
