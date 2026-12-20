"""HTTP client for the local EasyEDA bridge server.

Ported from the verified PowerShell probe work (bridge on http://127.0.0.1:49620).
Endpoints:
  GET  /health   -> {status, edaConnected, edaWindowCount, activeWindowId, ...}
  POST /execute  -> {code, windowId}  -> executes JS in the EDA editor context
                   returns {success, result, windowId}
Hard timeout on the bridge side is ~30s; we set our HTTP timeout just under it.
"""
from __future__ import annotations

import logging
from typing import Any, Optional

import httpx

from ...core.config import get_settings
from ...core.exceptions import AdapterNotAvailableError

log = logging.getLogger(__name__)


class EasyEDAHealth(dict):
    """Tiny typed view over the /health payload."""

    @property
    def connected(self) -> bool:
        return bool(self.get("edaConnected"))

    @property
    def window_count(self) -> int:
        return int(self.get("edaWindowCount", 0))

    @property
    def active_window_id(self) -> Optional[str]:
        return self.get("activeWindowId")


class BridgeEasyEDAAdapter:
    """Concrete adapter that drives 嘉立创EDA through the local bridge."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout: Optional[float] = None,
        client: Optional[httpx.Client] = None,
    ):
        settings = get_settings()
        self.base_url = (base_url or settings.easyeda_bridge_url).rstrip("/")
        self.timeout = timeout or settings.easyeda_bridge_timeout_s
        self._client = client  # injectable for tests

    # ---- connection ----------------------------------------------------
    def _get_client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=self.timeout)
        return self._client

    def is_available(self) -> bool:
        try:
            return self.health().connected
        except Exception:  # noqa: BLE001 — any failure means unavailable
            return False

    def health(self) -> EasyEDAHealth:
        try:
            r = self._get_client().get(f"{self.base_url}/health")
            r.raise_for_status()
            return EasyEDAHealth(r.json())
        except Exception as exc:  # noqa: BLE001
            raise AdapterNotAvailableError(
                f"EasyEDA bridge unreachable at {self.base_url}", details=str(exc)
            ) from exc

    def active_window_id(self) -> str:
        h = self.health()
        wid = h.active_window_id
        if not wid:
            raise AdapterNotAvailableError("EDA is not connected to the bridge (no active window)")
        return wid

    # ---- execution -----------------------------------------------------
    def execute(self, code: str, window_id: Optional[str] = None) -> Any:
        """Run a JS snippet in the EDA editor and return its `result`.

        The JS runs in the editor's async context and may use `await` and a
        top-level `return`. If window_id is omitted, the current active window
        is used.
        """
        wid = window_id or self.active_window_id()
        try:
            r = self._get_client().post(
                f"{self.base_url}/execute",
                json={"code": code, "windowId": wid},
            )
        except Exception as exc:  # noqa: BLE001
            raise AdapterNotAvailableError("bridge request failed", details=str(exc)) from exc
        if r.status_code >= 400:
            raise AdapterNotAvailableError(
                f"bridge returned {r.status_code}", details=r.text[:1000]
            )
        payload = r.json()
        if not payload.get("success"):
            raise AdapterNotAvailableError(
                "EDA execution failed", details=payload.get("error") or payload
            )
        return payload.get("result")
