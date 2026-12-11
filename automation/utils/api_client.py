"""Thin backend client used for test setup/teardown (keeps UI tests fast and independent)."""
import uuid

import requests

from automation.config import settings


class ApiClient:
    def __init__(self, role: str = "admin", base_url: str | None = None):
        self.base = (base_url or settings.API_BASE_URL).rstrip("/")
        self.role = role
        email, password = settings.creds(role)
        r = requests.post(f"{self.base}/api/auth/login/", json={"email": email, "password": password}, timeout=15)
        r.raise_for_status()
        self.token = r.json()["access"]

    @property
    def h(self):
        return {"Authorization": f"Bearer {self.token}"}

    def create_batch(self, **overrides) -> dict:
        code = overrides.pop("batch_code", f"AT-{uuid.uuid4().hex[:8].upper()}")
        body = {"batch_code": code, "name": f"Auto {code}", "organism": "Saccharomyces cerevisiae", "status": "active"}
        body.update(overrides)
        r = requests.post(f"{self.base}/api/batches/", json=body, headers=self.h, timeout=15)
        r.raise_for_status()
        return r.json()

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
