"""AI yield recommendation service backed by Anthropic Claude with deterministic fallback."""

import json
import logging

from django.conf import settings

logger = logging.getLogger(__name__)


def _deterministic_recommendation(metrics: dict, reason: str | None = None) -> dict:
    """Rule-based fermentation yield recommendation when Claude API is unavailable."""
    organism = metrics.get("organism", "Unknown organism")
    temp = float(metrics.get("current_temperature", 30.0))
    target_temp = float(metrics.get("target_temperature", 30.0))
    ph = float(metrics.get("current_ph", 5.5))
    target_ph = float(metrics.get("target_ph", 5.5))
    do = float(metrics.get("dissolved_oxygen", 45.0))
    substrate = float(metrics.get("substrate_concentration", 20.0))
    biomass = float(metrics.get("biomass_concentration", 2.0))

    recommendations = []
    gain_pct = 4.0
    risk_level = "low"

    temp_delta = temp - target_temp
    if abs(temp_delta) >= 1.5:
        recommendations.append(
            f"Stabilize temperature by {abs(temp_delta):.1f}°C toward {target_temp}°C to prevent enzyme denaturation."
        )
        gain_pct += 3.5
        risk_level = "high" if abs(temp_delta) >= 3.0 else "medium"
    else:
        recommendations.append(f"Maintain current thermal setpoint near {target_temp}°C.")

    ph_delta = ph - target_ph
    if abs(ph_delta) >= 0.4:
        recommendations.append(
            f"Correct pH drift ({ph:.2f} -> {target_ph:.2f}) via automated acid/base PID dosing."
        )
        gain_pct += 2.5
        if risk_level == "low":
            risk_level = "medium"

    if do < 30.0:
        recommendations.append(
            f"Increase agitation RPM and sparge airflow to raise dissolved oxygen from {do:.1f}% above 35%."
        )
        gain_pct += 4.5
        risk_level = "high" if do < 20.0 else "medium"

    if substrate < 10.0 and biomass > 3.0:
        recommendations.append(
            f"Initiate fed-batch carbon feed pulse (residual substrate is low at {substrate:.1f} g/L)."
        )
        gain_pct += 5.0

    result = {
        "source": "fallback",
        "model": "deterministic-rule-engine-v1",
        "predicted_yield_gain_pct": round(min(gain_pct, 25.0), 1),
        "risk_level": risk_level,
        "summary": f"Deterministic bioprocess optimization analysis for {organism}.",
        "recommendations": recommendations,
        "parameter_targets": {
            "temperature_c": round(target_temp, 2),
            "ph": round(target_ph, 2),
            "dissolved_oxygen_pct": max(35.0, round(do, 1)),
            "recommended_substrate_g_l": round(max(substrate, 25.0), 1),
        },
    }
    if reason:
        result["fallback_reason"] = reason
    return result


def get_ai_yield_recommendation(metrics: dict) -> dict:
    """Call Anthropic Claude API from backend, or return deterministic fallback."""
    api_key = getattr(settings, "ANTHROPIC_API_KEY", "").strip()
    model_name = getattr(settings, "ANTHROPIC_MODEL", "claude-3-5-sonnet-latest").strip()

    if not api_key:
        return _deterministic_recommendation(metrics, reason="ANTHROPIC_API_KEY not configured")

    prompt = (
        "You are an expert bioprocess fermentation engineer. Analyze the batch telemetry below "
        "and return ONLY valid JSON with keys: predicted_yield_gain_pct (number), "
        "risk_level ('low'|'medium'|'high'), summary (string), recommendations (array of strings), "
        "and parameter_targets (object with temperature_c, ph, dissolved_oxygen_pct, recommended_substrate_g_l).\n\n"
        f"Telemetry: {json.dumps(metrics)}"
    )

    try:
        import anthropic

        client = anthropic.Anthropic(api_key=api_key, timeout=15.0)
        response = client.messages.create(
            model=model_name,
            max_tokens=512,
            messages=[{"role": "user", "content": prompt}],
        )
        raw_text = "".join(
            block.text for block in response.content if getattr(block, "type", "") == "text"
        ).strip()
        # Strip optional markdown code fences
        if raw_text.startswith("```"):
            lines = raw_text.splitlines()
            raw_text = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:]).strip()
        parsed = json.loads(raw_text)
        return {
            "source": "claude",
            "model": model_name,
            "predicted_yield_gain_pct": float(parsed.get("predicted_yield_gain_pct", 0.0)),
            "risk_level": str(parsed.get("risk_level", "medium")),
            "summary": str(parsed.get("summary", "")),
            "recommendations": list(parsed.get("recommendations", [])),
            "parameter_targets": dict(parsed.get("parameter_targets", {})),
        }
    except Exception as exc:
        logger.warning("Anthropic recommendation failed; falling back: %s", exc.__class__.__name__)
        return _deterministic_recommendation(metrics, reason="Claude API unavailable")
