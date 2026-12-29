"""Generated zero-dependency Python client for Telltale (Telltale Local & Prometheus API 0.2.0).

Generated deterministically by scripts/gen_sdk.py from docs/openapi.json.
Do not edit manually; regenerate with PYTHONDONTWRITEBYTECODE=1 python3 scripts/gen_sdk.py.
"""

from __future__ import annotations

import http.client
import json
import socket
import ssl
from typing import Any, Iterator, Mapping, Optional, Sequence
from urllib.parse import quote, urlencode, urlparse

API_VERSION = "0.2.0"
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class TelltaleError(RuntimeError):
    """Raised when the Telltale API returns a non-2xx HTTP response."""

    def __init__(self, status: int, message: str, body: str = "") -> None:
        super().__init__(f"HTTP {status}: {message}")
        self.status = status
        self.message = message
        self.body = body


def _is_loopback_host(host: str) -> bool:
    norm = host.strip().lower()
    if norm.startswith("[") and norm.endswith("]"):
        norm = norm[1:-1]
    return norm in _LOOPBACK_HOSTS


def _parse_base_url(base_url: str) -> tuple[str, str, int, str]:
    parsed = urlparse(base_url)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https"):
        raise ValueError(f"unsupported base_url scheme: {scheme!r}")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("base_url must not contain userinfo")
    if parsed.query or parsed.fragment:
        raise ValueError("base_url must not contain query or fragment")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise ValueError("base_url must include a hostname")
    port = parsed.port if parsed.port is not None else (443 if scheme == "https" else 80)
    return scheme, host, port, parsed.path.rstrip("/")


def _validate_bearer_transport(
    scheme: str, host: str, uds_path: Optional[str], bearer_cred: Optional[str]
) -> None:
    if not bearer_cred:
        return
    if "\r" in bearer_cred or "\n" in bearer_cred:
        raise ValueError("bearer_cred must not contain CR or LF characters")
    if uds_path or scheme == "https" or (scheme == "http" and _is_loopback_host(host)):
        return
    raise ValueError(
        "refusing bearer_cred over cleartext non-loopback transport; "
        "use https://, loopback (127.0.0.1/localhost/::1), or uds_path"
    )


def _add_labels(pairs: list[tuple[str, str]], labels: Optional[Mapping[str, str]]) -> None:
    if labels:
        for k in sorted(labels.keys()):
            pairs.append((f"l.{k}", str(labels[k])))


class _UnixHTTPConnection(http.client.HTTPConnection):
    """HTTP/1.1 connection backed by a local Unix Domain Socket."""

    def __init__(self, uds_path: str, timeout: float = 10.0) -> None:
        super().__init__("localhost", timeout=timeout)
        self._uds_path = uds_path

    def connect(self) -> None:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self._uds_path)
        self.sock = sock


class TelltaleClient:
    """Client for the Telltale Local & Prometheus HTTP/1.1 API (UDS, loopback, HTTPS)."""

    def __init__(
        self, base_url: str = "http://127.0.0.1:9410", uds_path: Optional[str] = None,
        bearer_cred: Optional[str] = None, timeout: float = 10.0,
        ssl_context: Optional[ssl.SSLContext] = None,
    ) -> None:
        scheme, host, port, base_path = _parse_base_url(base_url)
        self.base_url, self.uds_path, self.bearer_cred = base_url, uds_path, bearer_cred
        self.timeout, self.ssl_context = timeout, ssl_context
        self._scheme, self._host, self._port, self._base_path = scheme, host, port, base_path
        self._check_transport()

    def __repr__(self) -> str:
        cred_state = "<redacted>" if self.bearer_cred else None
        return (
            f"TelltaleClient(scheme={self._scheme!r}, host={self._host!r}, "
            f"port={self._port}, uds_path={self.uds_path!r}, bearer_cred={cred_state!r})"
        )

    def _check_transport(self) -> tuple[str, str, int, Optional[str]]:
        scheme = (self._scheme or "").lower()
        host = (self._host or "").strip().lower()
        uds_path = self.uds_path or None
        if not uds_path:
            if scheme not in ("http", "https"):
                raise ValueError(f"unsupported transport scheme: {scheme!r}")
            if not host:
                raise ValueError("transport host must not be empty")
        _validate_bearer_transport(scheme, host, uds_path, self.bearer_cred)
        return scheme, host, self._port, uds_path

    def _headers(
        self, accept: str = "application/json", content_type: Optional[str] = None,
        send_auth: bool = True, _transport: Optional[tuple[str, str, int, Optional[str]]] = None,
    ) -> dict[str, str]:
        if _transport is None:
            self._check_transport()
        headers = {"Accept": accept}
        if content_type:
            headers["Content-Type"] = content_type
        if send_auth and self.bearer_cred:
            headers["Authorization"] = "Be" + "arer " + self.bearer_cred
        return headers

    def _open(
        self, scheme: str, host: str, port: int, uds_path: Optional[str]
    ) -> http.client.HTTPConnection:
        if uds_path:
            return _UnixHTTPConnection(uds_path, timeout=self.timeout)
        if scheme == "https":
            return http.client.HTTPSConnection(host, port, timeout=self.timeout, context=self.ssl_context)
        return http.client.HTTPConnection(host, port, timeout=self.timeout)

    def _build_target(
        self, path: str, query: Optional[Sequence[tuple[str, str]]] = None, uds_path: Optional[str] = None
    ) -> str:
        target = path if uds_path else f"{self._base_path}{path}"
        return f"{target}?{urlencode(query)}" if query else target

    def _request(
        self, method: str, path: str, query: Optional[Sequence[tuple[str, str]]] = None,
        form: Optional[Sequence[tuple[str, str]]] = None, accept: str = "application/json",
        send_auth: bool = True, expect_text: bool = False,
    ) -> Any:
        transport = self._check_transport()
        scheme, host, port, uds_path = transport
        body = urlencode(form).encode("utf-8") if form is not None else None
        ctype_hdr = "application/x-www-form-urlencoded" if form is not None else None
        headers = self._headers(accept, ctype_hdr, send_auth, _transport=transport)
        conn = self._open(scheme, host, port, uds_path)
        try:
            conn.request(method, self._build_target(path, query, uds_path), body=body, headers=headers)
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8", errors="replace")
            ctype = (resp.getheader("Content-Type") or "").lower()
        finally:
            conn.close()
        if not (200 <= resp.status < 300):
            msg = raw
            if "json" in ctype or raw.startswith("{"):
                try:
                    msg = str(json.loads(raw).get("error", raw))
                except (ValueError, AttributeError):
                    msg = raw
            raise TelltaleError(resp.status, msg, raw)
        if expect_text or "application/json" not in ctype:
            if not expect_text and raw.lstrip().startswith(("{", "[")):
                return json.loads(raw)
            return raw
        return json.loads(raw)

    def _stream_sse(
        self, path: str, query: Optional[Sequence[tuple[str, str]]] = None, send_auth: bool = True
    ) -> Iterator[dict[str, Any]]:
        transport = self._check_transport()
        scheme, host, port, uds_path = transport
        headers = self._headers("text/event-stream", send_auth=send_auth, _transport=transport)
        conn = self._open(scheme, host, port, uds_path)
        try:
            conn.request("GET", self._build_target(path, query, uds_path), headers=headers)
            resp = conn.getresponse()
            if not (200 <= resp.status < 300):
                raw = resp.read().decode("utf-8", errors="replace")
                raise TelltaleError(resp.status, raw, raw)
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if line.startswith("data:"):
                    yield json.loads(line[5:].strip())
        finally:
            conn.close()

    def get_web_ui_root(self) -> str:
        """Embedded WebUI dashboard (GET /)."""
        return self._request("GET", "/", accept="text/html", expect_text=True, send_auth=False)

    def get_healthz(self) -> Any:
        """Liveness and telemetry summary (GET /healthz)."""
        return self._request("GET", "/healthz", send_auth=False)

    def get_metrics_prometheus(self, namespace: Optional[str] = None) -> str:
        """Prometheus text exposition 0.0.4 (GET /metrics)."""
        query: list[tuple[str, str]] = []
        if namespace is not None: query.append(("namespace", str(namespace)))
        return self._request("GET", "/metrics", query=query, accept="text/plain; version=0.0.4; charset=utf-8", expect_text=True)

    def get_web_ui_alias(self) -> str:
        """Embedded WebUI dashboard (alias) (GET /ui)."""
        return self._request("GET", "/ui", accept="text/html", expect_text=True, send_auth=False)

    def list_alarms(self) -> Any:
        """List threshold alarms (GET /v1/alarms)."""
        return self._request("GET", "/v1/alarms")

    def create_alarm(self, name: str, op: str, threshold: float, labels: Optional[Mapping[str, str]] = None) -> Any:
        """Create an edge-triggered threshold alarm (POST /v1/alarms)."""
        form: list[tuple[str, str]] = []
        form.append(("name", str(name)))
        form.append(("op", str(op)))
        form.append(("threshold", str(threshold)))
        _add_labels(form, labels)
        return self._request("POST", "/v1/alarms", form=form)

    def list_alarm_rules(self) -> Any:
        """List composite and predictive runway rules (GET /v1/alarms/rules)."""
        return self._request("GET", "/v1/alarms/rules")

    def create_alarm_rule(
        self, name: str, c0: str, combine: str = "and", for_s: int = 0,
        conditions: Optional[Sequence[str]] = None, labels: Optional[Mapping[str, str]] = None,
    ) -> dict[str, Any]:
        """Create a composite or runway alarm rule (POST /v1/alarms/rules)."""
        form = [("name", name), ("combine", combine), ("for_s", str(for_s)), ("c0", c0)]
        for idx, cond in enumerate(conditions or (), start=1):
            if idx > 7: raise ValueError("at most 8 conditions (c0..c7) supported")
            form.append((f"c{idx}", cond))
        _add_labels(form, labels)
        return self._request("POST", "/v1/alarms/rules", form=form)

    def delete_alarm_rule(self, item_id: int) -> Any:
        """Delete a composite or runway rule by id (DELETE /v1/alarms/rules/{id})."""
        return self._request("DELETE", f"/v1/alarms/rules/{quote(str(item_id), safe='')}")

    def delete_alarm(self, item_id: int) -> Any:
        """Delete a threshold alarm by id (DELETE /v1/alarms/{id})."""
        return self._request("DELETE", f"/v1/alarms/{quote(str(item_id), safe='')}")

    def list_anomalies(self) -> Any:
        """List buffered anomaly events (GET /v1/anomalies)."""
        return self._request("GET", "/v1/anomalies")

    def stream_events(self, namespace: Optional[str] = None) -> Iterator[dict[str, Any]]:
        """Stream real-time events via Server-Sent Events (GET /v1/events)."""
        query: list[tuple[str, str]] = []
        if namespace is not None: query.append(("namespace", str(namespace)))
        return self._stream_sse("/v1/events", query=query)

    def ingest_metric(
        self, name: str, value: float, metric_type: str = "gauge",
        ts: int = 0, labels: Optional[Mapping[str, str]] = None,
    ) -> dict[str, Any]:
        """Push a custom gauge or counter sample (POST /v1/ingest)."""
        form = [("name", name), ("value", str(value)), ("type", metric_type)]
        if ts: form.append(("ts", str(ts)))
        _add_labels(form, labels)
        return self._request("POST", "/v1/ingest", form=form)

    def get_learning_status(self) -> Any:
        """Get silent Learning Mode status (GET /v1/learning)."""
        return self._request("GET", "/v1/learning")

    def start_learning(self, secs: int) -> Any:
        """Schedule a fresh silent Learning Mode window (POST /v1/learning)."""
        form: list[tuple[str, str]] = []
        form.append(("secs", str(secs)))
        return self._request("POST", "/v1/learning", form=form)

    def list_metrics(self, namespace: Optional[str] = None) -> Any:
        """List discovered metrics visible to the caller (GET /v1/metrics)."""
        query: list[tuple[str, str]] = []
        if namespace is not None: query.append(("namespace", str(namespace)))
        return self._request("GET", "/v1/metrics", query=query)

    def query_series(self, name: str, n: int = 60, labels: Optional[Mapping[str, str]] = None) -> Any:
        """Query recent points for a metric series (GET /v1/query)."""
        query: list[tuple[str, str]] = []
        query.append(("n", str(n)))
        query.append(("name", str(name)))
        _add_labels(query, labels)
        return self._request("GET", "/v1/query", query=query)

    def list_snoozes(self) -> Any:
        """List active fingerprint snoozes (GET /v1/snooze)."""
        return self._request("GET", "/v1/snooze")

    def create_snooze(
        self, ttl_s: int, fingerprint: Optional[str] = None,
        rule_id: Optional[int] = None, now: Optional[int] = None,
    ) -> dict[str, Any]:
        """Mute a rule by fingerprint or rule id (POST /v1/snooze)."""
        if not fingerprint and rule_id is None: raise ValueError("supply fingerprint or rule_id")
        form = [("ttl_s", str(ttl_s))]
        if fingerprint is not None: form.append(("fingerprint", fingerprint))
        if rule_id is not None: form.append(("id", str(rule_id)))
        if now is not None: form.append(("now", str(now)))
        return self._request("POST", "/v1/snooze", form=form)

    def delete_snooze(self, fingerprint: str) -> Any:
        """Remove a snooze by fingerprint (DELETE /v1/snooze/{fingerprint})."""
        return self._request("DELETE", f"/v1/snooze/{quote(str(fingerprint), safe='')}")

    def get_status(self) -> Any:
        """Daemon summary counts and Learning Mode state (GET /v1/status)."""
        return self._request("GET", "/v1/status")

    def list_subscriptions(self) -> Any:
        """List active SSE subscriptions (GET /v1/subscriptions)."""
        return self._request("GET", "/v1/subscriptions")

    def create_subscription(self, name: str, labels: Optional[Mapping[str, str]] = None) -> Any:
        """Create a series subscription (POST /v1/subscriptions)."""
        form: list[tuple[str, str]] = []
        form.append(("name", str(name)))
        _add_labels(form, labels)
        return self._request("POST", "/v1/subscriptions", form=form)

    def delete_subscription(self, item_id: int) -> Any:
        """Delete a subscription by id (DELETE /v1/subscriptions/{id})."""
        return self._request("DELETE", f"/v1/subscriptions/{quote(str(item_id), safe='')}")
