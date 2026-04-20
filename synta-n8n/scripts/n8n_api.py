"""Shared n8n REST API client.

Reads config from ~/.claude/skills/synta-n8n/config.env (or $SYNTA_N8N_CONFIG).
All other scripts import from this module.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

SKILL_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = Path(os.environ.get("SYNTA_N8N_CONFIG", SKILL_DIR / "config.env"))
LOG_DIR = SKILL_DIR / "logs"
BACKUP_DIR = SKILL_DIR / "backups"

LOG_DIR.mkdir(exist_ok=True)
BACKUP_DIR.mkdir(exist_ok=True)

log = logging.getLogger("synta-n8n")
if not log.handlers:
    log.setLevel(logging.INFO)
    fh = logging.FileHandler(LOG_DIR / "synta-n8n.log")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    log.addHandler(fh)


def _load_env(path: Path) -> Dict[str, str]:
    env: Dict[str, str] = {}
    if not path.exists():
        return env
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


class ConfigError(RuntimeError):
    pass


class N8nClient:
    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout: int = 30,
    ):
        env = _load_env(CONFIG_PATH)
        self.base_url = (base_url or os.environ.get("N8N_URL") or env.get("N8N_URL", "")).rstrip("/")
        self.api_key = api_key or os.environ.get("N8N_API_KEY") or env.get("N8N_API_KEY", "")
        if not self.base_url or not self.api_key:
            raise ConfigError(
                f"N8N_URL or N8N_API_KEY missing. Create {CONFIG_PATH} (see config.example.env)."
            )
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {"X-N8N-API-KEY": self.api_key, "Content-Type": "application/json"}
        )

    def _request(
        self,
        method: str,
        path: str,
        json_body: Any = None,
        params: Optional[Dict[str, Any]] = None,
        retries: int = 2,
    ) -> requests.Response:
        url = f"{self.base_url}/api/v1/{path.lstrip('/')}"
        last: Optional[Exception] = None
        for attempt in range(retries + 1):
            try:
                log.info("%s %s params=%s", method, url, params)
                r = self.session.request(
                    method, url, json=json_body, params=params, timeout=self.timeout
                )
                if r.status_code >= 500 and attempt < retries:
                    log.warning("retry %s/%s after 5xx: %s", attempt + 1, retries, r.status_code)
                    time.sleep(2 ** attempt)
                    continue
                return r
            except requests.RequestException as e:
                last = e
                log.warning("network error attempt %s: %s", attempt + 1, e)
                if attempt < retries:
                    time.sleep(2 ** attempt)
                    continue
                raise
        raise RuntimeError(f"request failed after retries: {last}")

    def list_workflows(self, active: Optional[bool] = None, limit: int = 100) -> List[Dict]:
        params: Dict[str, Any] = {"limit": limit}
        if active is not None:
            params["active"] = "true" if active else "false"
        r = self._request("GET", "workflows", params=params)
        r.raise_for_status()
        data = r.json()
        return data.get("data", data if isinstance(data, list) else [])

    def get_workflow(self, workflow_id: str) -> Dict:
        r = self._request("GET", f"workflows/{workflow_id}")
        r.raise_for_status()
        return r.json()

    def create_workflow(self, workflow: Dict) -> Dict:
        r = self._request("POST", "workflows", json_body=workflow)
        if r.status_code >= 400:
            raise RuntimeError(f"create failed {r.status_code}: {r.text[:500]}")
        return r.json()

    def update_workflow(self, workflow_id: str, workflow: Dict) -> Dict:
        r = self._request("PUT", f"workflows/{workflow_id}", json_body=workflow)
        if r.status_code >= 400:
            raise RuntimeError(f"update failed {r.status_code}: {r.text[:500]}")
        return r.json()

    def delete_workflow(self, workflow_id: str) -> Dict:
        r = self._request("DELETE", f"workflows/{workflow_id}")
        if r.status_code >= 400:
            raise RuntimeError(f"delete failed {r.status_code}: {r.text[:500]}")
        return r.json() if r.text else {"id": workflow_id, "deleted": True}

    def activate_workflow(self, workflow_id: str) -> Dict:
        r = self._request("POST", f"workflows/{workflow_id}/activate")
        r.raise_for_status()
        return r.json()

    def deactivate_workflow(self, workflow_id: str) -> Dict:
        r = self._request("POST", f"workflows/{workflow_id}/deactivate")
        r.raise_for_status()
        return r.json()

    def list_executions(
        self,
        workflow_id: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 20,
    ) -> List[Dict]:
        params: Dict[str, Any] = {"limit": limit}
        if workflow_id:
            params["workflowId"] = workflow_id
        if status:
            params["status"] = status
        r = self._request("GET", "executions", params=params)
        r.raise_for_status()
        data = r.json()
        return data.get("data", [])

    def get_execution(self, execution_id: str, include_data: bool = True) -> Dict:
        params = {"includeData": "true" if include_data else "false"}
        r = self._request("GET", f"executions/{execution_id}", params=params)
        r.raise_for_status()
        return r.json()

    def ping(self) -> bool:
        try:
            r = self._request("GET", "workflows", params={"limit": 1})
            return r.status_code == 200
        except Exception:
            return False


def save_json(obj: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False))


def load_json(path: Path) -> Any:
    return json.loads(path.read_text())


def cli_ok(msg: str) -> None:
    print(f"[OK] {msg}")


def cli_err(msg: str, code: int = 1) -> None:
    print(f"[ERR] {msg}", file=sys.stderr)
    sys.exit(code)


def cli_warn(msg: str) -> None:
    print(f"[WARN] {msg}", file=sys.stderr)
