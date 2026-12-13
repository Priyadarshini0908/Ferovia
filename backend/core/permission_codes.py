"""Permission codes, their plain-words labels and the seeded designations (the single source of truth)."""

PERMISSIONS = {
    "batch.view": "View the dashboard, batches, samples, KPIs and alerts",
    "batch.create": "Create batches (also CSV import and photos)",
    "batch.edit_setpoints": "Edit batch details and setpoints, start, pause or abort",
    "batch.complete": "Mark a batch Completed",
    "batch.reopen": "Reopen a Completed batch",
    "batch.delete": "Delete batches",
    "reading.add": "Add sensor readings (manual and CSV)",
    "sample.manage": "Add, edit and delete samples",
    "alert.acknowledge": "Acknowledge alerts",
    "simulator.run": "Run the Kinetic Simulator",
    "ai.recommend": "Run AFIE evaluations and AI recommendations",
    "report.generate": "Download batch reports (PDF)",
    "device.view": "View devices",
    "device.manage": "Manage devices",
    "organism.manage": "Edit organism presets",
    "user.manage": "Manage users and their designations",
}
ALL_CODES = list(PERMISSIONS)

# An Employee without a designation (a fresh self-registration) may only look.
NO_DESIGNATION_CODES = ["batch.view"]

SEED_DESIGNATIONS = {
    "Process Operator": ["batch.view", "batch.create", "reading.add", "alert.acknowledge", "simulator.run", "report.generate", "device.view"],
    "QC Analyst": ["batch.view", "sample.manage", "batch.complete", "alert.acknowledge", "simulator.run", "report.generate"],
    "Process Engineer": [c for c in ALL_CODES if c not in ("batch.delete", "device.manage", "organism.manage", "user.manage")],
}


def ordered(codes) -> list[str]:
    have = set(codes or [])
    return [c for c in ALL_CODES if c in have]
