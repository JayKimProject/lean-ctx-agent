import json
from typing import Any

import requests


class LeanCtxError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"HTTP {status}: {message}")
        self.status = status


class LeanCtxClient:
    """Thin Python client for the lean-ctx HTTP server."""

    def __init__(self, base_url: str = "http://127.0.0.1:8080", bearer_token: str = ""):
        self.base_url = base_url.rstrip("/")
        self._session = requests.Session()
        if bearer_token:
            self._session.headers["Authorization"] = f"Bearer {bearer_token}"

    def health(self) -> str:
        resp = self._session.get(f"{self.base_url}/health", timeout=5)
        resp.raise_for_status()
        return resp.text.strip()

    def list_tools(self, limit: int = 60) -> list[dict]:
        resp = self._session.get(
            f"{self.base_url}/v1/tools",
            params={"limit": limit},
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json().get("tools", [])

    def call(self, name: str, arguments: dict[str, Any] | None = None) -> str:
        body: dict[str, Any] = {"name": name}
        if arguments:
            body["arguments"] = arguments
        resp = self._session.post(
            f"{self.base_url}/v1/tools/call",
            json=body,
            timeout=30,
        )
        if not resp.ok:
            raise LeanCtxError(resp.status_code, resp.text[:400])
        data = resp.json()
        result = data.get("result", data)
        return _to_text(result)


def _to_text(result: Any) -> str:
    if isinstance(result, str):
        return result
    if isinstance(result, list):
        parts = []
        for item in result:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(item.get("text", ""))
            elif isinstance(item, str):
                parts.append(item)
            else:
                parts.append(json.dumps(item))
        return "\n".join(parts)
    if isinstance(result, dict):
        if "text" in result:
            return str(result["text"])
        if "content" in result:
            return _to_text(result["content"])
    return json.dumps(result, indent=2)
