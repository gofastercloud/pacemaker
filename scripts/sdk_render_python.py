"""Deterministic zero-dependency Python SDK renderer for Telltale OpenAPI specs."""

from __future__ import annotations

import re
from typing import Any

_CAMEL_1 = re.compile(r"([a-z0-9])([A-Z])")
_CAMEL_2 = re.compile(r"([A-Z]+)([A-Z][a-z])")
_PY_RESERVED = {"type": "metric_type", "id": "item_id"}

_PYPROJECT_TEMPLATE = """[build-system]
requires = ["setuptools>=61"]
build-backend = "setuptools.build_meta"

[project]
name = "bordersquirrel-telltale-client"
version = "{version}"
description = "Zero-dependency Python client for the Telltale Local & Prometheus API."
readme = "../README.md"
requires-python = ">=3.9"
license = {{ text = "MIT" }}
dependencies = []

[project.urls]
Homepage = "https://telltale.bordersquirrel.io"

[tool.setuptools]
py-modules = ["telltale_client"]
"""

_CLIENT_PREAMBLE = '''"""Generated zero-dependency Python client for Telltale ({title} {version}).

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

API_VERSION = "{version}"
_LOOPBACK_HOSTS = frozenset({{"127.0.0.1", "localhost", "::1"}})


class TelltaleError(RuntimeError):
    """Raised when the Telltale API returns a non-2xx HTTP response."""

    def __init__(self, status: int, message: str, body: str = "") -> None:
        super().__init__(f"HTTP {{status}}: {{message}}")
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
        raise ValueError(f"unsupported base_url scheme: {{scheme!r}}")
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
    if "\\r" in bearer_cred or "\\n" in bearer_cred:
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
            pairs.append((f"l.{{k}}", str(labels[k])))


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
            f"TelltaleClient(scheme={{self._scheme!r}}, host={{self._host!r}}, "
            f"port={{self._port}}, uds_path={{self.uds_path!r}}, bearer_cred={{cred_state!r}})"
        )

    def _check_transport(self) -> tuple[str, str, int, Optional[str]]:
        scheme = (self._scheme or "").lower()
        host = (self._host or "").strip().lower()
        uds_path = self.uds_path or None
        if not uds_path:
            if scheme not in ("http", "https"):
                raise ValueError(f"unsupported transport scheme: {{scheme!r}}")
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
        headers = {{"Accept": accept}}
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
        target = path if uds_path else f"{{self._base_path}}{{path}}"
        return f"{{target}}?{{urlencode(query)}}" if query else target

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
            if "json" in ctype or raw.startswith("{{"):
                try:
                    msg = str(json.loads(raw).get("error", raw))
                except (ValueError, AttributeError):
                    msg = raw
            raise TelltaleError(resp.status, msg, raw)
        if expect_text or "application/json" not in ctype:
            if not expect_text and raw.lstrip().startswith(("{{", "[")):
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
'''

_CUSTOM_METHODS = {
    "ingestMetric": '''    def ingest_metric(
        self, name: str, value: float, metric_type: str = "gauge",
        ts: int = 0, labels: Optional[Mapping[str, str]] = None,
    ) -> dict[str, Any]:
        """Push a custom gauge or counter sample (POST {path})."""
        form = [("name", name), ("value", str(value)), ("type", metric_type)]
        if ts: form.append(("ts", str(ts)))
        _add_labels(form, labels)
        return self._request("POST", "{path}", form=form)''',
    "createAlarmRule": '''    def create_alarm_rule(
        self, name: str, c0: str, combine: str = "and", for_s: int = 0,
        conditions: Optional[Sequence[str]] = None, labels: Optional[Mapping[str, str]] = None,
    ) -> dict[str, Any]:
        """Create a composite or runway alarm rule (POST {path})."""
        form = [("name", name), ("combine", combine), ("for_s", str(for_s)), ("c0", c0)]
        for idx, cond in enumerate(conditions or (), start=1):
            if idx > 7: raise ValueError("at most 8 conditions (c0..c7) supported")
            form.append((f"c{{idx}}", cond))
        _add_labels(form, labels)
        return self._request("POST", "{path}", form=form)''',
    "createSnooze": '''    def create_snooze(
        self, ttl_s: int, fingerprint: Optional[str] = None,
        rule_id: Optional[int] = None, now: Optional[int] = None,
    ) -> dict[str, Any]:
        """Mute a rule by fingerprint or rule id (POST {path})."""
        if not fingerprint and rule_id is None: raise ValueError("supply fingerprint or rule_id")
        form = [("ttl_s", str(ttl_s))]
        if fingerprint is not None: form.append(("fingerprint", fingerprint))
        if rule_id is not None: form.append(("id", str(rule_id)))
        if now is not None: form.append(("now", str(now)))
        return self._request("POST", "{path}", form=form)''',
}


def _snake_case(name: str) -> str:
    return _CAMEL_1.sub(r"\1_\2", _CAMEL_2.sub(r"\1_\2", name)).lower()


def _py_type(schema: dict[str, Any]) -> str:
    return {"integer": "int", "number": "float", "boolean": "bool"}.get(schema.get("type"), "str")


def _collect_params(
    items: list[tuple[str, dict[str, Any], bool]], target_var: str,
    req_args: list[str], opt_args: list[str],
) -> list[str]:
    lines: list[str] = []
    has_labels = False
    for name, schema, required in items:
        if name == "l.*":
            has_labels = True
            continue
        aname = _PY_RESERVED.get(name, _snake_case(name))
        pt = _py_type(schema)
        if required:
            req_args.append(f"{aname}: {pt}")
            lines.append(f'        {target_var}.append(("{name}", str({aname})))')
        elif "default" in schema:
            opt_args.append(f"{aname}: {pt} = {schema['default']!r}")
            lines.append(f'        {target_var}.append(("{name}", str({aname})))')
        else:
            opt_args.append(f"{aname}: Optional[{pt}] = None")
            lines.append(f'        if {aname} is not None: {target_var}.append(("{name}", str({aname})))')
    if has_labels:
        opt_args.append("labels: Optional[Mapping[str, str]] = None")
        lines.append(f"        _add_labels({target_var}, labels)")
    return lines


def _render_method(op: dict[str, Any]) -> str:
    op_id, method, path = op["operation_id"], op["method"], op["path"]
    if op_id in _CUSTOM_METHODS:
        return _CUSTOM_METHODS[op_id].format(path=path)
    fn_name = _snake_case(op_id)
    summary = op["summary"].replace('"', "'")
    is_sse = op["response_content_type"] == "text/event-stream"
    expect_text = op["response_content_type"].startswith("text/") and not is_sse and path != "/healthz"
    args: list[str] = ["self"]
    path_expr = f'"{path}"'
    for p in op["path_params"]:
        aname = _PY_RESERVED.get(p["name"], _snake_case(p["name"]))
        args.append(f"{aname}: {_py_type(p['schema'])}")
        path_expr = path_expr.replace("{" + p["name"] + "}", f"{{quote(str({aname}), safe='')}}")
    if not path_expr.startswith('f"') and "{" in path_expr:
        path_expr = "f" + path_expr
    req_args: list[str] = []
    opt_args: list[str] = []
    q_items = [(p["name"], p["schema"], p["required"]) for p in op["query_params"]]
    b_items = [(k, s, k in op["body_required"]) for k, s in op["body_props"]]
    query_lines = _collect_params(q_items, "query", req_args, opt_args)
    form_lines = _collect_params(b_items, "form", req_args, opt_args)
    args.extend(req_args + opt_args)
    ret = "Iterator[dict[str, Any]]" if is_sse else ("str" if expect_text else "Any")
    lines = [f"    def {fn_name}({', '.join(args)}) -> {ret}:", f'        """{summary} ({method} {path})."""']
    if query_lines:
        lines += ["        query: list[tuple[str, str]] = []"] + query_lines
    if form_lines:
        lines += ["        form: list[tuple[str, str]] = []"] + form_lines
    call_args = [path_expr] if is_sse else [f'"{method}"', path_expr]
    if query_lines: call_args.append("query=query")
    if form_lines: call_args.append("form=form")
    if not is_sse and expect_text:
        call_args += [f'accept="{op["response_content_type"]}"', "expect_text=True"]
    if op["public"]: call_args.append("send_auth=False")
    lines.append(f"        return self.{'_stream_sse' if is_sse else '_request'}({', '.join(call_args)})")
    return "\n".join(lines)


def render_python_sdk(model: dict[str, Any]) -> dict[str, str]:
    """Render pyproject.toml and telltale_client.py deterministically."""
    pyproject = _PYPROJECT_TEMPLATE.format(version=model["version"])
    preamble = _CLIENT_PREAMBLE.format(title=model["title"], version=model["version"])
    methods = "\n\n".join(_render_method(op) for op in model["operations"])
    return {
        "sdk/python/pyproject.toml": pyproject,
        "sdk/python/telltale_client.py": preamble.rstrip() + "\n\n" + methods + "\n",
    }
