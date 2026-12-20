"""Thin backend client used for test setup/teardown (keeps UI tests fast and independent)."""
import time
import uuid

import requests

from config import settings


class ApiClient:
    def __init__(self, role: str = "admin", base_url: str | None = None):
        self.base = (base_url or settings.API_BASE_URL).rstrip("/")
        self.role = role
        self._login()

    def _login(self):
        email, password = settings.creds(self.role)
        r = requests.post(f"{self.base}/api/auth/login/", json={"email": email, "password": password}, timeout=15)
        r.raise_for_status()
        self.token, self._at = r.json()["access"], time.monotonic()

    @property
    def h(self):
        if time.monotonic() - self._at > 20 * 60:   # the access token lasts 30 minutes, a shard runs longer
            self._login()
        return {"Authorization": f"Bearer {self.token}"}

    def create_employee(self, designation: str | None = None) -> dict:
        """Admin adds an employee. Returns the account, including its one-time temporary_password."""
        tag = uuid.uuid4().hex[:10]
        ids = {d["name"]: d["id"] for d in self._list("api/auth/designations/")}
        body = {"full_name": "Appium Employee", "email": f"appium.{tag}@example.com", "employee_id": f"AP-{tag}",
                "designation_id": ids[designation] if designation else None}
        r = requests.post(f"{self.base}/api/auth/users/", json=body, headers=self.h, timeout=15)
        r.raise_for_status()
        return r.json()

    def _list(self, path: str) -> list:
        r = requests.get(f"{self.base}/{path}", headers=self.h, timeout=15)
        r.raise_for_status()
        data = r.json()
        return data["results"] if isinstance(data, dict) else data

    def set_own_password(self, email: str, temporary: str, new: str) -> None:
        """What the employee does at first sign-in, done through the API."""
        token = requests.post(f"{self.base}/api/auth/login/", json={"email": email, "password": temporary}, timeout=15).json()["access"]
        r = requests.post(f"{self.base}/api/auth/change-password/", headers={"Authorization": f"Bearer {token}"}, timeout=15,
                          json={"old_password": temporary, "new_password": new, "new_password_confirm": new})
        r.raise_for_status()

    def delete_user(self, user_id: int) -> None:
        requests.delete(f"{self.base}/api/auth/users/{user_id}/", headers=self.h, timeout=15)

    # What the lifecycle requires before a batch may be started: media + lots, sterilisation, seed train, probe calibration, strain.
    UPSTREAM = [
        ("media", {"medium_name": "YPD", "components": [{"name": "Glucose", "quantity": 20, "unit": "g/L", "lot_number": "LOT-G-001"},
                                                        {"name": "Yeast extract", "quantity": 10, "unit": "g/L", "lot_number": "LOT-Y-014"}]}),
        ("sterilisation", {"temperature_c": 121, "hold_minutes": 20}),
        ("seed-train", {"seed_id": "SEED-AUTO-001", "inoculum_volume_ml": 50, "od600": 4.2, "age_hours": 16}),
        ("calibration", {"probe": "ph", "buffer_low": 4.01, "buffer_high": 7.0}),
        ("calibration", {"probe": "do", "buffer_low": 0, "buffer_high": 100}),
        ("strain", {"cell_bank_id": "MCB-AUTO-01", "passage_number": 3}),
    ]

    def record_upstream(self, batch_id: int) -> None:
        for name, body in self.UPSTREAM:
            requests.put(f"{self.base}/api/batches/{batch_id}/upstream/{name}/", json=body, headers=self.h, timeout=15).raise_for_status()

    def set_status(self, batch_id: int, status: str) -> None:
        requests.patch(f"{self.base}/api/batches/{batch_id}/", json={"status": status}, headers=self.h, timeout=15).raise_for_status()

    def create_batch(self, **overrides) -> dict:
        """Create a batch in the wanted status the way the lifecycle allows: Planned, record the upstream checklist, then start
        (and pause). Only finished history (completed/aborted) can be created directly."""
        code = overrides.pop("batch_code", f"AT-{uuid.uuid4().hex[:8].upper()}")
        want = overrides.pop("status", "active")
        body = {"batch_code": code, "name": f"Auto {code}", "organism": "Saccharomyces cerevisiae"}
        body.update(overrides)
        direct = want in ("planned", "completed", "aborted")
        r = requests.post(f"{self.base}/api/batches/", json={**body, "status": want if direct else "planned"}, headers=self.h, timeout=15)
        r.raise_for_status()
        batch = r.json()
        if not direct:
            self.record_upstream(batch["id"])
            self.set_status(batch["id"], "active")
            if want == "paused":
                self.set_status(batch["id"], "paused")
            batch = self.get_batch(batch["id"]).json()
        return batch

    def delete_batch(self, batch_id: int) -> None:
        requests.delete(f"{self.base}/api/batches/{batch_id}/", headers=self.h, timeout=15)

    def list_batches(self, **params) -> dict:
        r = requests.get(f"{self.base}/api/batches/", params=params, headers=self.h, timeout=15)
        r.raise_for_status()
        return r.json()

    def get_batch(self, batch_id: int) -> requests.Response:
        return requests.get(f"{self.base}/api/batches/{batch_id}/", headers=self.h, timeout=15)

    def unread_count(self) -> int:
        r = requests.get(f"{self.base}/api/alerts/unread-count/", headers=self.h, timeout=15)
        r.raise_for_status()
        return r.json()["unread_count"]

    def profile(self) -> dict:
        r = requests.get(f"{self.base}/api/auth/profile/", headers=self.h, timeout=15)
        r.raise_for_status()
        return r.json()

    def patch_profile(self, **fields) -> dict:
        r = requests.patch(f"{self.base}/api/auth/profile/", json=fields, headers=self.h, timeout=15)
        r.raise_for_status()
        return r.json()
