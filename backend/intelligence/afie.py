"""AFIE: Automated Fermentation Intelligence Engine (rule & threshold evaluator)."""

from .models import AlertCategory, AlertSeverity

AFIE_RULES = [
    {
        "category": AlertCategory.TEMPERATURE,
        "metric": "Temperature deviation (|current - target|)",
        "warning_threshold": 1.5,
        "critical_threshold": 3.0,
        "unit": "°C",
    },
    {
        "category": AlertCategory.PH,
        "metric": "pH deviation (|current - target|)",
        "warning_threshold": 0.4,
        "critical_threshold": 0.8,
        "unit": "pH units",
    },
    {
        "category": AlertCategory.DISSOLVED_OXYGEN,
        "metric": "Dissolved Oxygen (DO)",
        "warning_threshold": 30.0,
        "critical_threshold": 20.0,
        "unit": "%",
    },
    {
        "category": AlertCategory.DURATION,
        "metric": "Active batch elapsed duration",
        "warning_threshold": 72.0,
        "critical_threshold": 120.0,
        "unit": "hours",
    },
]


def evaluate_telemetry(
    *,
    current_temperature: float,
    target_temperature: float,
    current_ph: float,
    target_ph: float,
    dissolved_oxygen: float,
    elapsed_hours: float = 0.0,
) -> dict:
    """Evaluate fermentation telemetry against AFIE rules and return alerts & recommendations."""
    findings = []

    temp_diff = round(current_temperature - target_temperature, 2)
    abs_temp = abs(temp_diff)
    if abs_temp >= 3.0:
        direction = "above" if temp_diff > 0 else "below"
        findings.append(
            {
                "severity": AlertSeverity.CRITICAL,
                "category": AlertCategory.TEMPERATURE,
                "title": f"Critical temperature excursion ({abs_temp}°C {direction} target)",
                "message": f"Current temperature {current_temperature}°C deviates from target {target_temperature}°C by {abs_temp}°C.",
                "recommendation": (
                    "Engage emergency cooling jacket immediately."
                    if temp_diff > 0
                    else "Increase heating loop duty cycle and verify jacket flow."
                ),
                "metric_value": current_temperature,
                "threshold_value": target_temperature,
            }
        )
    elif abs_temp >= 1.5:
        direction = "above" if temp_diff > 0 else "below"
        findings.append(
            {
                "severity": AlertSeverity.WARNING,
                "category": AlertCategory.TEMPERATURE,
                "title": f"Temperature drift warning ({abs_temp}°C {direction} target)",
                "message": f"Temperature {current_temperature}°C is {abs_temp}°C away from setpoint {target_temperature}°C.",
                "recommendation": "Tune PID cooling/heating loop and check thermal probe calibration.",
                "metric_value": current_temperature,
                "threshold_value": target_temperature,
            }
        )

    ph_diff = round(current_ph - target_ph, 2)
    abs_ph = abs(ph_diff)
    if abs_ph >= 0.8:
        action = "acid dosing pump" if ph_diff > 0 else "alkali/base dosing pump"
        findings.append(
            {
                "severity": AlertSeverity.CRITICAL,
                "category": AlertCategory.PH,
                "title": f"Critical pH deviation ({abs_ph} units from target)",
                "message": f"Current pH {current_ph} deviates significantly from target pH {target_ph}.",
                "recommendation": f"Verify {action} line integrity and perform two-point pH probe check.",
                "metric_value": current_ph,
                "threshold_value": target_ph,
            }
        )
    elif abs_ph >= 0.4:
        findings.append(
            {
                "severity": AlertSeverity.WARNING,
                "category": AlertCategory.PH,
                "title": f"pH drift warning ({abs_ph} units from target)",
                "message": f"pH {current_ph} has drifted from target {target_ph}.",
                "recommendation": "Check buffer reservoir level and acid/base feed pump rate.",
                "metric_value": current_ph,
                "threshold_value": target_ph,
            }
        )

    if dissolved_oxygen < 20.0:
        findings.append(
            {
                "severity": AlertSeverity.CRITICAL,
                "category": AlertCategory.DISSOLVED_OXYGEN,
                "title": f"Critical hypoxia: Dissolved Oxygen at {dissolved_oxygen}%",
                "message": "Dissolved oxygen dropped below 20% critical threshold, risking anaerobic stress.",
                "recommendation": "Increase impeller RPM, raise aeration sparge rate, or supplement pure O2.",
                "metric_value": dissolved_oxygen,
                "threshold_value": 20.0,
            }
        )
    elif dissolved_oxygen < 30.0:
        findings.append(
            {
                "severity": AlertSeverity.WARNING,
                "category": AlertCategory.DISSOLVED_OXYGEN,
                "title": f"Low Dissolved Oxygen warning ({dissolved_oxygen}%)",
                "message": "Dissolved oxygen is below the 30% operational floor.",
                "recommendation": "Step up agitation speed by 10–15% and monitor foam level.",
                "metric_value": dissolved_oxygen,
                "threshold_value": 30.0,
            }
        )
    elif dissolved_oxygen > 90.0:
        findings.append(
            {
                "severity": AlertSeverity.INFO,
                "category": AlertCategory.DISSOLVED_OXYGEN,
                "title": f"High Dissolved Oxygen ({dissolved_oxygen}%)",
                "message": "DO exceeds 90%, indicating low oxygen uptake rate or late stationary phase.",
                "recommendation": "Confirm substrate availability and check for culture harvest readiness.",
                "metric_value": dissolved_oxygen,
                "threshold_value": 90.0,
            }
        )

    if elapsed_hours >= 120.0:
        findings.append(
            {
                "severity": AlertSeverity.CRITICAL,
                "category": AlertCategory.DURATION,
                "title": f"Batch duration exceeded critical limit ({elapsed_hours:.1f}h)",
                "message": "Fermentation has run past 120 hours; lysis or contamination risk increases.",
                "recommendation": "Sample for sterility/viability and schedule immediate harvest evaluation.",
                "metric_value": round(elapsed_hours, 2),
                "threshold_value": 120.0,
            }
        )
    elif elapsed_hours >= 72.0:
        findings.append(
            {
                "severity": AlertSeverity.WARNING,
                "category": AlertCategory.DURATION,
                "title": f"Extended batch runtime ({elapsed_hours:.1f}h)",
                "message": "Active batch has exceeded 72 hours.",
                "recommendation": "Check residual substrate concentration and plan harvest window.",
                "metric_value": round(elapsed_hours, 2),
                "threshold_value": 72.0,
            }
        )

    severities = {f["severity"] for f in findings}
    if AlertSeverity.CRITICAL in severities:
        overall_status = "critical"
    elif AlertSeverity.WARNING in severities:
        overall_status = "attention"
    else:
        overall_status = "nominal"

    return {
        "overall_status": overall_status,
        "findings_count": len(findings),
        "findings": findings,
    }
