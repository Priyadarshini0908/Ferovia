"""Permission codes, their plain-words labels and the seeded designations (the single source of truth)."""

PERMISSIONS = {
    "batch.view": "View the dashboard, batches, samples, KPIs and alerts",
    "batch.create": "Create batches (also CSV import and photos)",
    "batch.edit_setpoints": "Edit batch details and setpoints",
    "batch.operate": "Start, pause and abort batches",
    "batch.complete": "Mark a batch Completed",
    "batch.reopen": "Reopen a Completed batch",
    "batch.delete": "Delete batches",
    "reading.add": "Add sensor readings (manual and CSV)",
    "sample.manage": "Add and edit lab results (samples)",
    "sample.delete": "Delete samples",
    "qc.verify": "Mark lab results QC verified",
    "sample.reject": "Reject a lab result with a reason (QC)",
    "upstream.record": "Record the upstream checklist: media, sterilisation, seed train, probe calibration, strain",
    "downstream.record": "Record downstream steps (harvest, separation, purification, formulation and packaging)",
    "product_qc.enter": "Enter the final product QC (purity, potency)",
    "batch.release": "Release a batch after QC sign-off",
    "alert.acknowledge": "Acknowledge alerts",
    "simulator.run": "Run the Kinetic Simulator",
    "ai.recommend": "Run AFIE evaluations and AI recommendations",
    "report.generate": "Download batch reports (PDF)",
    "device.view": "View devices",
    "device.manage": "Manage devices",
    "alert.thresholds": "Edit alert thresholds (organism temperature, pH and DO limits)",
    "organism.manage": "Edit organism presets",
    "user.manage": "Manage users and their designations",
}
ALL_CODES = list(PERMISSIONS)

# Segregation of duties: the Admin account type holds every code EXCEPT these. Only a QC Analyst (a designation that
# carries qc.verify) can sign off a lab result; an Admin may assign that designation but cannot verify a sample.
ADMIN_EXCLUDED_CODES = frozenset({"qc.verify", "sample.reject", "product_qc.enter", "batch.release"})
ADMIN_CODES = [c for c in ALL_CODES if c not in ADMIN_EXCLUDED_CODES]

# An Employee without a designation may only look.
NO_DESIGNATION_CODES = ["batch.view"]

# Segregation of duties: the Engineer plans, the Operator runs, QC checks. seed_demo re-applies these on every deploy.
SEED_DESIGNATIONS = {
    "Process Operator": ["batch.view", "batch.operate", "reading.add", "alert.acknowledge", "device.view",
                         "upstream.record", "downstream.record"],
    "QC Analyst": ["batch.view", "sample.manage", "qc.verify", "sample.reject", "product_qc.enter", "batch.release", "report.generate"],
    "Process Engineer": ["batch.view", "batch.create", "batch.edit_setpoints", "batch.complete", "simulator.run", "ai.recommend",
                         "report.generate", "device.view", "alert.thresholds"],
}


def ordered(codes) -> list[str]:
    have = set(codes or [])
    return [c for c in ALL_CODES if c in have]
