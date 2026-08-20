"""
Thin HTTP client for the Localizely REST API.
Auth: X-Api-Token header (Private API key from Localizely account settings).
Docs: https://api.localizely.com/swagger-ui/index.html
"""

from typing import Any

import requests


class LocalizelyError(Exception):
    """Raised when the Localizely API returns a non-2xx response."""

    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        super().__init__(f"Localizely API error {status_code}: {message}")


class LocalizelyClient:
    BASE_URL = "https://api.localizely.com/v1"

    def __init__(self, api_token: str):
        self.session = requests.Session()
        self.session.headers.update(
            {
                "X-Api-Token": api_token,
                "Accept": "application/json",
            }
        )

    def _raise_for_status(self, response: requests.Response) -> None:
        if response.status_code == 401:
            raise LocalizelyError(401, "Invalid or missing LOCALIZELY_API_TOKEN")
        if response.status_code == 403:
            raise LocalizelyError(403, "Access denied — check API key permissions or project ID")
        if response.status_code == 404:
            raise LocalizelyError(404, f"Resource not found: {response.url}")
        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After", "unknown")
            raise LocalizelyError(429, f"Rate limit hit — retry after {retry_after}s")
        if not response.ok:
            try:
                body = response.json()
            except Exception:
                body = response.text
            raise LocalizelyError(response.status_code, str(body))

    def get(self, path: str, params: dict = None) -> Any:
        response = self.session.get(f"{self.BASE_URL}{path}", params=params)
        self._raise_for_status(response)
        if response.content:
            return response.json()
        return {}

    def get_raw(self, path: str, params: dict = None) -> bytes:
        """Return raw bytes (for file downloads)."""
        response = self.session.get(f"{self.BASE_URL}{path}", params=params)
        self._raise_for_status(response)
        return response.content

    def post(self, path: str, json: dict = None, params: dict = None) -> Any:
        response = self.session.post(
            f"{self.BASE_URL}{path}",
            json=json,
            params=params,
        )
        self._raise_for_status(response)
        if response.content:
            return response.json()
        return {"status": "ok"}

    def post_multipart(self, path: str, params: dict, files: dict) -> Any:
        """POST with multipart/form-data and query params (for file uploads)."""
        response = self.session.post(
            f"{self.BASE_URL}{path}",
            params=params,
            files=files,
        )
        self._raise_for_status(response)
        if response.content:
            return response.json()
        return {"status": "ok"}

    def delete(self, path: str) -> Any:
        response = self.session.delete(f"{self.BASE_URL}{path}")
        self._raise_for_status(response)
        if response.content:
            return response.json()
        return {"status": "deleted"}
