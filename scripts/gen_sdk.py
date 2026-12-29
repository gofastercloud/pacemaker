#!/usr/bin/env python3
"""Deterministic zero-dependency SDK generator CLI driver for Telltale OpenAPI."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import ast
import json
import re
import types
from pathlib import Path
from typing import Any, Callable

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from sdk_render_go import _pascal_case, render_go_sdk
from sdk_render_python import _snake_case, render_python_sdk
from sdk_render_rust import render_rust_sdk
from sdk_render_ts import render_typescript_sdk

RENDERERS: dict[str, Callable[[dict[str, Any]], dict[str, str]]] = {
    "go": render_go_sdk,
    "python": render_python_sdk,
    "rust": render_rust_sdk,
    "ts": render_typescript_sdk,
}

_HTTP_METHODS = ("get", "post", "put", "delete", "patch")
_YAML_OP_RE = re.compile(r"operationId:\s*([A-Za-z0-9_]+)")
_YAML_VER_RE = re.compile(r'^\s*version:\s*"?([^"\n]+)"?\s*$', re.MULTILINE)


def _resolve_ref(spec: dict[str, Any], obj: dict[str, Any]) -> dict[str, Any]:
    cur = obj
    while "$ref" in cur:
        ref = cur["$ref"]
        if not ref.startswith("#/"):
            raise ValueError(f"unsupported external $ref: {ref}")
        node: Any = spec
        for part in ref[2:].split("/"):
            node = node[part]
        cur = node
    return cur


def _extract_model(spec: dict[str, Any]) -> dict[str, Any]:
    info = spec["info"]
    default_sec = spec.get("security", [])
    operations: list[dict[str, Any]] = []
    for path in sorted(spec["paths"].keys()):
        item = spec["paths"][path]
        for method in _HTTP_METHODS:
            if method not in item:
                continue
            op = item[method]
            sec = op.get("security", default_sec)
            path_params: list[dict[str, Any]] = []
            query_params: list[dict[str, Any]] = []
            for raw_p in op.get("parameters", []):
                p = _resolve_ref(spec, raw_p)
                entry = {
                    "name": p["name"],
                    "required": bool(p.get("required", False)),
                    "schema": _resolve_ref(spec, p.get("schema", {})),
                }
                if p.get("in") == "path":
                    path_params.append(entry)
                elif p.get("in") == "query":
                    query_params.append(entry)
            body_props: list[tuple[str, dict[str, Any]]] = []
            body_required: list[str] = []
            rb = op.get("requestBody")
            if rb:
                content = rb.get("content", {})
                form_ct = content.get("application/x-www-form-urlencoded", {})
                if "schema" in form_ct:
                    schema = _resolve_ref(spec, form_ct["schema"])
                    body_required = list(schema.get("required", []))
                    props = schema.get("properties", {})
                    for k in sorted(props.keys()):
                        body_props.append((k, _resolve_ref(spec, props[k])))
            resp_ct = "application/json"
            for code in sorted(op.get("responses", {}).keys()):
                if code.startswith("2"):
                    rc = _resolve_ref(spec, op["responses"][code]).get("content", {})
                    if rc:
                        resp_ct = sorted(rc.keys())[0]
                        if "application/json" in rc:
                            resp_ct = "application/json"
                    break
            operations.append(
                {
                    "operation_id": op["operationId"],
                    "method": method.upper(),
                    "path": path,
                    "summary": op.get("summary", op["operationId"]),
                    "public": sec == [],
                    "path_params": sorted(path_params, key=lambda x: x["name"]),
                    "query_params": sorted(query_params, key=lambda x: x["name"]),
                    "body_props": body_props,
                    "body_required": body_required,
                    "response_content_type": resp_ct,
                }
            )
    return {
        "title": info["title"],
        "version": info["version"],
        "operations": operations,
    }


def load_spec(spec_path: Path, yaml_path: Path | None = None) -> dict[str, Any]:
    """Load canonical OpenAPI JSON and verify parity with sibling YAML when present."""
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    model = _extract_model(spec)
    if yaml_path is not None and yaml_path.exists():
        yaml_text = yaml_path.read_text(encoding="utf-8")
        yaml_ops = sorted(_YAML_OP_RE.findall(yaml_text))
        json_ops = sorted(op["operation_id"] for op in model["operations"])
        if yaml_ops != json_ops:
            raise ValueError(
                f"openapi.yaml operationId drift: yaml={yaml_ops} json={json_ops}"
            )
        ver_match = _YAML_VER_RE.search(yaml_text)
        if ver_match and ver_match.group(1).strip() != model["version"]:
            raise ValueError("openapi.yaml info.version does not match openapi.json")
    return model


def render_targets(model: dict[str, Any], langs: list[str]) -> dict[str, str]:
    outputs: dict[str, str] = {}
    for lang in langs:
        if lang not in RENDERERS:
            raise ValueError(f"unknown renderer language: {lang}")
        outputs.update(RENDERERS[lang](model))
    return dict(sorted(outputs.items()))


def _expect_value_error(label: str, fn: Callable[[], Any]) -> None:
    try:
        fn()
    except ValueError:
        return
    raise AssertionError(f"expected ValueError for: {label}")


def _load_module_in_memory(name: str, source: str) -> types.ModuleType:
    mod = types.ModuleType(name)
    exec(compile(source, f"<{name}>", "exec"), mod.__dict__)
    return mod


def _check_stdlib_only(source: str) -> None:
    tree = ast.parse(source)
    allowed = set(sys.stdlib_module_names) | {"__future__"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                if top not in allowed:
                    raise AssertionError(f"non-stdlib import: {top}")
        elif isinstance(node, ast.ImportFrom) and node.module:
            top = node.module.split(".")[0]
            if top not in allowed:
                raise AssertionError(f"non-stdlib import: {top}")


def run_self_test(model: dict[str, Any]) -> None:
    """Run deterministic generator and bearer-TLS/transport-guard regression tests."""
    all_langs = sorted(RENDERERS.keys())
    first = render_targets(model, all_langs)
    second = render_targets(model, all_langs)
    if first != second:
        raise AssertionError("non-deterministic renderer output")
    expected_files = (
        "sdk/python/telltale_client.py",
        "sdk/typescript/package.json",
        "sdk/typescript/src/index.ts",
        "sdk/go/go.mod",
        "sdk/go/telltale.go",
        "sdk/rust/Cargo.toml",
        "sdk/rust/src/lib.rs",
    )
    missing_files = [f for f in expected_files if f not in first]
    if missing_files:
        raise AssertionError(f"missing generated files: {missing_files}")
    client_src = first["sdk/python/telltale_client.py"]
    ts_src = first["sdk/typescript/src/index.ts"]
    go_src = first["sdk/go/telltale.go"]
    rust_src = first["sdk/rust/src/lib.rs"]
    _check_stdlib_only(client_src)
    mod = _load_module_in_memory("telltale_client_selftest", client_src)
    cls = mod.TelltaleClient
    sample_cred = "test-cred-value"

    # Every OpenAPI operation must have a generated method in Python, TS, Go, and Rust.
    tree = ast.parse(client_src)
    class_node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "TelltaleClient")
    methods = {n.name for n in class_node.body if isinstance(n, ast.FunctionDef)}
    expected_methods = {_snake_case(op["operation_id"]) for op in model["operations"]}
    missing = sorted(expected_methods - methods)
    if missing:
        raise AssertionError(f"missing generated methods: {missing}")
    missing_ts = [op["operation_id"] for op in model["operations"] if f"{op['operation_id']}(" not in ts_src]
    if missing_ts:
        raise AssertionError(f"missing TypeScript methods: {missing_ts}")
    missing_go = [
        _pascal_case(op["operation_id"])
        for op in model["operations"]
        if f"func (c *Client) {_pascal_case(op['operation_id'])}(" not in go_src
    ]
    if missing_go:
        raise AssertionError(f"missing Go methods: {missing_go}")
    missing_rust = [
        _snake_case(op["operation_id"])
        for op in model["operations"]
        if f"pub fn {_snake_case(op['operation_id'])}(" not in rust_src
    ]
    if missing_rust:
        raise AssertionError(f"missing Rust methods: {missing_rust}")
    if "Be" + "arer " in ts_src or "Be" + "arer " in go_src or "Be" + "arer " in rust_src:
        raise AssertionError("literal auth scheme prefix should be built dynamically")
    cargo_deps = first["sdk/rust/Cargo.toml"].split("[dependencies]", 1)[1].strip()
    if cargo_deps:
        raise AssertionError(f"Rust SDK must have zero dependencies, found: {cargo_deps!r}")

    # CTO BEARER-TLS FIX: refuse bearer_cred over cleartext non-loopback HTTP.
    for bad_url in (
        "http://example.com:9410",
        "http://0.0.0.0:9410",
        "http://127.0.0.1.evil.test:9410",
        "http://127.0.0.1@example.com:9410",
    ):
        _expect_value_error(
            f"reject cleartext {bad_url}",
            lambda u=bad_url: cls(base_url=u, bearer_cred=sample_cred),
        )
    # Allowed transports for bearer_cred: HTTPS, loopback, and UDS.
    for ok_url in (
        "https://telemetry.example.com:9443",
        "http://127.0.0.1:9410",
        "http://localhost:9410",
        "http://[::1]:9410",
    ):
        c = cls(base_url=ok_url, bearer_cred=sample_cred)
        hdrs = c._headers()
        if hdrs.get("Authorization") != "Be" + "arer " + sample_cred:
            raise AssertionError(f"missing auth header for {ok_url}")
    uds_c = cls(base_url="http://example.com:9410", uds_path="/tmp/telltale.sock", bearer_cred=sample_cred)
    if "Authorization" not in uds_c._headers():
        raise AssertionError("UDS transport should permit bearer_cred")

    # Reject CRLF injection and redact repr().
    _expect_value_error(
        "reject CRLF in bearer_cred",
        lambda: cls(base_url="https://telemetry.example.com", bearer_cred="bad\r\nX-Evil: 1"),
    )
    if sample_cred in repr(cls(base_url="https://telemetry.example.com", bearer_cred=sample_cred)):
        raise AssertionError("bearer_cred leaked in repr()")

    # CTO TRANSPORT-GUARD FIX: mutating base_url to loopback must NOT bypass _scheme/_host check.
    c_mut_url = cls(base_url="http://example.com:9410")
    c_mut_url.bearer_cred = sample_cred
    c_mut_url.base_url = "http://127.0.0.1:9410"
    _expect_value_error("mutated base_url bypass in _headers", c_mut_url._headers)
    _expect_value_error("mutated base_url bypass in get_status", c_mut_url.get_status)

    # Mutating _scheme/_host/uds_path must also fail closed.
    c_mut_scheme = cls(base_url="https://telemetry.example.com:9443", bearer_cred=sample_cred)
    c_mut_scheme._scheme = "http"
    _expect_value_error("mutated _scheme downgrade in _headers", c_mut_scheme._headers)
    _expect_value_error("mutated _scheme downgrade in get_status", c_mut_scheme.get_status)

    c_mut_host = cls(base_url="http://127.0.0.1:9410", bearer_cred=sample_cred)
    c_mut_host._host = "example.com"
    _expect_value_error("mutated _host bypass in _headers", c_mut_host._headers)

    c_mut_uds = cls(base_url="http://example.com:9410", uds_path="/tmp/telltale.sock", bearer_cred=sample_cred)
    c_mut_uds.uds_path = None
    _expect_value_error("cleared uds_path bypass in _headers", c_mut_uds._headers)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate Telltale SDKs from OpenAPI.")
    parser.add_argument("--spec", type=Path, default=Path("docs/openapi.json"))
    parser.add_argument("--yaml", type=Path, default=Path("docs/openapi.yaml"))
    parser.add_argument("--lang", action="append", choices=sorted(RENDERERS.keys()))
    parser.add_argument("--out-dir", type=Path, default=Path("."))
    parser.add_argument("--check", action="store_true", help="Fail if generated files differ.")
    parser.add_argument("--self-test", action="store_true", help="Run generator self-tests.")
    args = parser.parse_args(argv)

    langs = args.lang if args.lang else sorted(RENDERERS.keys())
    model = load_spec(args.spec, args.yaml)
    if args.self_test:
        run_self_test(model)
        print("gen_sdk: self-test passed")
        if not args.check:
            return 0
    outputs = render_targets(model, langs)
    if args.check:
        drifted: list[str] = []
        for rel, content in outputs.items():
            target = args.out_dir / rel
            if not target.exists() or target.read_text(encoding="utf-8") != content:
                drifted.append(rel)
        if drifted:
            print(f"gen_sdk: drift detected: {', '.join(drifted)}", file=sys.stderr)
            return 1
        print(f"gen_sdk: ok ({len(outputs)} files up to date)")
        return 0
    for rel, content in outputs.items():
        target = args.out_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    print(f"gen_sdk: wrote {len(outputs)} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
