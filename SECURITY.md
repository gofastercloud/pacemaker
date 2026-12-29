# Security Policy & Posture

**Telltale** (`telltale.bordersquirrel.io`, `gofastercloud/telltale`) is a local, single-user observability daemon designed to run unprivileged without OAuth credentials, cloud accounts, or external orchestrator dependencies. This document describes the **implemented security controls** in the v0.3.0 codebase alongside current operational caveats.

## Capability, FFI & Dependency Surface

Declared in [`package.blood`](package.blood) (toolchain Blood `0.0.25+`, package `bordersquirrel_telltale`):

- **Capabilities (`caps` / `test_caps`):** `.Clock`, `.Env`, `.Fs`, `.Net`, `.Process`, `.Stdio`
- **Read-only OS probe FFI (`ffi.symbols`):** `statvfs`, `sysctlbyname`, `mach_host_self`, `host_statistics64`, `getloadavg` — owner-approved read-only kernel queries replacing shell subprocess forks where available.
- **Dependencies (`deps`):** zero external third-party packages. Only first-party Blood packages — `mcp`, `mcp.stdio` (requires `.Stdio`), and `toml` (plus transitive `jsonrpc`), all BLAKE3-pinned in [`package.lock`](package.lock).
- **Zero credential access:** opt-in AI harness collectors (`src/harness_usage.blood`) invoke only public CLI stats commands or read local `.jsonl` session logs (`--claude-dir` / `$HOME/.claude/projects`). All harness collectors are disabled by default.

## Implemented Controls

| Control | Mechanism | Source |
| --- | --- | --- |
| Fail-closed UID lookup | `current_uid_checked()` fails closed with `PacemakerError` (never falls back to root UID `0`) if `Unix.pair()` or `Unix.peer()` fails. | `src/api_http_guard.blood`, `src/api_http.blood` |
| `0700` UDS listener & owner/symlink checks | `check_uds_mode`, `check_uds_stat`, `verify_existing_uds_ok`, and `verify_created_uds` explicitly reject symlinks, non-sockets, unexpected owners, and non-`0700` modes. Listener binds via `Unix.listen_with_mode(..., 448u32)` and checks `peer.uid()` on accept. | `src/api_http_guard.blood`, `src/api_http.blood` |
| UDS client & notifier peer verification | `daemon_call` and `notify_uds_line_with_uid` verify non-symlink socket type via `lstat`, connect natively via `std.sys.Unix` (no shell-outs), and close immediately on `peer.uid()` mismatch or lookup failure. Replies in `daemon_call` are capped at `4 MiB`. | `src/mcp_client.blood`, `src/probe.blood` |
| State directory & `0600` atomic writes | `check_state_dir` rejects symlinks, non-directories, and any mode other than exact `0700`. `state_write_atomic` writes `runtime.state` and `learning.state` via `std.sys.AtomicFile.create(path, 384u32)` (`0600`), calls `abort()` on failure, and commits with `SyncMode.Ordered`. | `src/config.blood`, `src/learning.blood` |
| Loopback CSRF & DNS-rebinding guard | `check_loopback_csrf` validates `Host`, `Origin`, and `Sec-Fetch-Site` on loopback HTTP routes (`127.0.0.1` only), failing closed if `listener_local_port` cannot determine the bound port (never falls back to port `0`). | `src/api_http_guard.blood`, `src/api_http.blood` |
| Metric namespace isolation & AuthN/AuthZ | `POST /v1/ingest` unconditionally enforces `<namespace>_<name>` (`[a-z][a-z0-9]{1,23}_`, `400` if unnamespaced) and reserves built-in prefixes (`host_`, `telltale_`, `gpu_`, `cgroup_`, `harness_`, `proc_`, `sys_`, `403` on spoof attempts). Per-namespace `max_series` defaults to `64` within the global `256` cap. `[[ingest.namespaces]]` grants enforce `read`/`write`/`read_write`/`*` scopes, `uids` (`SO_PEERCRED`), and constant-time SHA-256 `credential_sha256` matching (plaintext credentials are never stored or logged). Denials increment `telltale_ingest_auth_denied_total{reason}`. | `src/ingest_auth.blood`, `src/ingest_auth_crypto.blood`, `src/api_routes.blood`, `src/metrics_http.blood` |
| Byte-accurate bounded HTTP wire I/O | `api_read_request` tracks raw byte lengths (avoiding lossy UTF-8 truncation) up to `API_MAX_REQUEST = 16384`. Shared `http_wire` enforces `8192`-byte header caps, `50 ms` read/write deadlines, and `128` poll/retry limits on both `ApiServer` and `MetricsServer`. | `src/api_http_guard.blood`, `src/http_wire.blood`, `src/metrics_http.blood` |
| Strict input, label & timestamp bounds | `MAX_METRIC_NAME_LEN = 128`, `MAX_LABEL_KEY_LEN = 64`, `MAX_LABEL_VALUE_LEN = 256`, `MAX_LABELS_PER_SERIES = 16`, `API_MAX_PARAMS = 64`, percent-decoding via `std.url.decode_component`, duplicate-label rejection, escaped canonical keys, Prometheus label escaping, finite-float checks, non-negative monotonic counter enforcement, and `std.sys.Clock.now()` default when `ts_ns == 0`. | `src/registry_schema.blood`, `src/api.blood`, `src/ingest.blood`, `src/main.blood` |
| Strict TOML configuration | `parse_file_config` delegates to first-party Blood `pkg/toml` with explicit key allow-lists, finite-float checks, namespace/grant validation, and `API_MAX_ENTRIES` caps. | `src/config.blood` |
| Zero-fork native probes & bounded subprocesses | Read-only native probes (`src/probe_native.blood`) fail closed to `.None` on swap/sysctl failure and avoid double-counting purgeable/external pages. Subprocess fallbacks and `du` runs (`src/probe_cmd.blood`, `src/probe_du.blood`) enforce `stdin/stderr: .Null`, `own_group: true`, `reset_sigpipe: true`, `--` option termination, `5 s` timeout, `256 KiB` stdout cap, and graceful handling of transient `ENOENT`/`du` exit `1`. Harness collectors use bounded execution and reads. | `src/probe_native.blood`, `src/probe_cmd.blood`, `src/probe_du.blood`, `src/harness_usage.blood` |
| Read-only WebUI & strict CSP | Embedded `<28 KiB` single-page WebUI (`GET /`, `GET /ui`) loads zero external CDN assets, never exposes write credentials, and sets strict `WEBUI_CSP` (`default-src 'none'; connect-src 'self'; img-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`), `X-Content-Type-Options: nosniff`, and `X-Frame-Options: DENY`. | `src/webui.blood`, `src/webui_custom.blood`, `src/api_http.blood` |
| SDK transport-level Bearer guard | All four generated SDKs (`sdk/python`, `sdk/typescript`, `sdk/go`, `sdk/rust`) refuse `bearer_cred` over cleartext non-loopback `http://`, embedded userinfo/query/fragment URLs, or CR/LF characters. Validation checks actual socket transport fields (`scheme`, `host`, `port`, `uds_path`) at construction and before every request. Verified by `scripts/gen_sdk.py --self-test`. | `scripts/sdk_render_*.py`, `sdk/*` |
| SSE anomaly parity | `format_anomaly_event` emits `labels`, `welford_z`, `ewma_mean`, and `mad_z` on live `ingest_anomaly` SSE frames, ensuring accurate per-series anomaly badges in the WebUI and SSE consumers. | `src/ingest.blood` |

## Current Caveats & Operational Notes

- **Unconfigured loopback reads:** When zero `[[ingest.namespaces]]` grants exist, unauthenticated loopback `GET /metrics` receives a read-only all-access principal so local scraping works out of the box. Configure `[[ingest.namespaces]]` grants to require SHA-256 credential grants on all `/metrics` and `/v1/*` reads.
- **Rust SDK TLS:** Rust `std` does not bundle TLS. `sdk/rust` accepts `https://` URLs with `bearer_cred` and fails closed when attempting a raw socket without an external TLS adapter. Use `uds_path`, loopback HTTP, or a local TLS-terminating proxy.
- **Buffered `GET /v1/anomalies` ingest shape:** Live SSE `ingest_anomaly` frames include `labels`, `welford_z`, `ewma_mean`, and `mad_z`; the buffered `GET /v1/anomalies` copy currently omits the three statistical z-score fields (documented in [`docs/API.md`](docs/API.md)).
- **Default per-namespace series quota:** All custom namespaces default to `max_series = 64` within the global `256` custom series cap. Raising `[[ingest.namespaces]].max_series` (up to `256`) requires explicit configuration.

## Operational Hardening Guidance

- Prefer `TELLTALE_API_UDS` inside a dedicated mode `0700` user-owned directory (never `/tmp` or symlinks) over `TELLTALE_API_HTTP_PORT`.
- Always bind `TELLTALE_METRICS_ADDR` / `prometheus_bind` to loopback (`127.0.0.1:9408`) unless fronted by an authenticated TLS reverse proxy.
- Configure explicit `[[ingest.namespaces]]` grants with least-privilege `scopes` and SHA-256 `credential_sha256` digests whenever multiple local apps or remote proxies push metrics.
- Leave `--harness` disabled unless you explicitly intend to run local CLI stats commands or read `$HOME/.claude/projects`.
- Never place credentials in metric names, label values, alarm names, or `telltale.toml`.

## Reporting Vulnerabilities

Do not file public issues containing exploit payloads, credentials, or private host logs. Report security issues privately to the `gofastercloud/telltale` maintainers with:

1. Affected commit or version (`telltale --version`), OS, and Blood toolchain version.
2. Exact component (`src/<file>.blood`, `scripts/<file>.py`, or `sdk/<lang>`), reproduction steps, and minimal non-sensitive fixture.
3. Impact assessment relative to the trust boundaries in [`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md).
