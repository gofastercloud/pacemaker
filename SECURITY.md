# Security Policy & Posture

`pacemaker` is a local, single-user observability daemon designed to run unprivileged without OAuth tokens, cloud credentials, or external orchestrator dependencies. This document records the **implemented** controls in HEAD (`d7c87ff`) separately from **open Carbon review findings** that require remediation.

## Capability & Dependency Surface

Declared in [`package.blood`](package.blood) (toolchain Blood `0.0.25+`):

- **Capabilities (`caps` / `test_caps`):** `.Clock`, `.Env`, `.Fs`, `.Net`, `.Process`, `.Stdio`
- **Dependencies (`deps`):** first-party Blood packages only — `mcp`, `mcp.stdio` (requires `.Stdio`), `toml` (plus transitive `jsonrpc`, all hash-pinned with BLAKE3 in [`package.lock`](package.lock))
- **Zero credential access:** AI harness collectors (`src/harness_usage.blood`) invoke only public CLI stats commands (`agy usage --json`, `opencode stats --days N --json`) or read local `.jsonl` session logs (`--claude-dir` / `$HOME/.claude/projects`). All harness collectors are disabled by default.

## Implemented Controls

| Control | Mechanism | Source |
| --- | --- | --- |
| State directory hardening | `check_state_dir` rejects symlinks (`st.kind == .Symlink`), non-directories, and any mode other than exact `0700` (`(st.mode & 511u16) != 448u16`). New directories are created with `create_dir_mode(dir, 448u32)`. | `src/config.blood` |
| Durable `0600` atomic state writes | `state_write_atomic` writes `runtime.state` and `learning.state` via `std.sys.AtomicFile.create(path, 384u32)` (`0600`), calls `abort()` on write failure, and commits with `SyncMode.Ordered`. `state_read_text` verifies the target is a regular non-symlink file. | `src/config.blood`, `src/learning.blood` |
| `0700` UDS API listener | `ApiServer.start` refuses existing non-socket paths (`s.kind != .Other`), unlinks stale sockets, creates the socket with `Unix.listen_with_mode(p, 16, 448u32)` (`0700`), and verifies `peer.uid() == my_uid` on accepted connections. | `src/api_http.blood` |
| UDS notifier peer verification | `notify_uds_line_with_uid` checks `lstat` (rejects symlinks and non-sockets), connects natively via `std.sys.Unix` (no `sh -c nc -U` shell-out), and closes immediately on `peer.uid()` mismatch or lookup error. `notify_uds_line` fails closed when self-UID lookup fails. | `src/probe.blood` |
| Loopback-only local API TCP | `ApiServer.start` binds `PACEMAKER_API_HTTP_PORT` exclusively to `std.sys.SocketAddr.localhost(port)` (`127.0.0.1`). | `src/api_http.blood` |
| Bounded OS probe subprocesses | `run_cmd_stdout_bounded` uses `std.sys.spawn_io` with `stdin: .Null`, `stderr: .Null`, `own_group: true`, `reset_sigpipe: true`, a single end-to-end deadline (`DEFAULT_PROBE_TIMEOUT_MS = 5000`), stdout cap (`DEFAULT_PROBE_MAX_BYTES = 262144`), and `child.abort()` on timeout/overflow. `df -k --` and `du -sk --` pass `--` to block option injection. | `src/probe.blood` |
| Bounded `/proc` and cgroup reads | `read_text_bounded` reads host files in `8 KiB` chunks up to `DEFAULT_PROBE_MAX_BYTES`. | `src/probe.blood` |
| Bounded Prometheus HTTP I/O | `recv_http_head_fd` (`8192` byte cap, `50 ms` deadline, `128` polls) and `send_all_fd` (`50 ms` deadline, `128` `WouldBlock` retries, fails closed on error) prevent silent/slow clients from stalling the daemon loop. | `src/metrics_http.blood` |
| Strict metric/label validation | `validate_metric_name` (`[a-zA-Z_:][a-zA-Z0-9_:]*`), `validate_label_key` (`[a-zA-Z_][a-zA-Z0-9_]*`), duplicate-key rejection, escaped canonical series keys (`escape_label_value`), Prometheus label escaping (`prom_escape`), and `is_finite_f64` / non-negative counter enforcement. | `src/registry_schema.blood`, `src/ingest.blood`, `src/metrics_http.blood` |
| Strict TOML configuration | `parse_file_config` delegates to 1P Blood `pkg/toml` with explicit key allow-lists (`check_entries`), finite-float checks (`is_finite`), metric-name checks, and `API_MAX_ENTRIES` caps. | `src/config.blood` |
| Bounded client response buffer | `daemon_call` caps replies at `DAEMON_MAX_RESPONSE_BYTES = 4194304` (4 MiB). | `src/mcp_client.blood` |

## Open Carbon Review Findings

> [!WARNING]
> The items below are **not yet remediated** in HEAD (`d7c87ff`). Operators exposing loopback TCP endpoints or enabling opt-in harness collectors must treat them as active risks until the corresponding SDRs land.

| ID | Severity | Finding | Current Code | Target Remediation |
| --- | --- | --- | --- | --- |
| `SEC-01` | High | **Fail-open UID lookup & unverified UDS client.** `current_uid()` returns `0u32` (root) if `Unix.pair()` or `Unix.peer()` fails, risking privileged peer bypass. `daemon_call` does not check `lstat` (symlink) or server `peer.uid()`. `ApiServer.start` should explicitly reject `.Symlink` with a dedicated error. | `src/api_http.blood` (`current_uid`, `ApiServer.start`), `src/mcp_client.blood` (`daemon_call`) | [`SDR-001`](docs/sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) |
| `SEC-02` | High | **Missing loopback CSRF / DNS-rebinding protection.** Neither `api_http.blood` nor `metrics_http.blood` inspects `Host`, `Origin`, or `Sec-Fetch-Site`. A malicious browser tab can issue cross-origin requests to `127.0.0.1:<port>` (including `POST /v1/ingest`, `POST /v1/alarms`, `POST /v1/learning`, `POST /v1/snooze`, and `GET /v1/events`). `MetricsServer.bind` also accepts non-loopback `PACEMAKER_METRICS_ADDR` (e.g. `0.0.0.0:9408`) without explicit opt-in guard. | `src/api_http.blood`, `src/metrics_http.blood` | [`SDR-002`](docs/sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `SEC-03` | Medium | **Unbounded label/param dimensions & `ts=0` default.** `registry_schema.blood` checks syntax and duplicates but does not cap metric-name length, label count per series, or label key/value byte lengths. `api.blood` `parse_params` does not cap parameter count; `create_alarm` and `parse_cond` do not verify finite floats; omitted `ts` on `POST /v1/ingest` defaults to `0u64` instead of `Clock.now()`. `state_read_text` uses unbounded `Fs.read_text`. | `src/registry_schema.blood`, `src/api.blood`, `src/config.blood` | [`SDR-002`](docs/sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md), [`SDR-001`](docs/sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) |
| `SEC-04` | Medium | **Unbounded harness subprocesses & JSONL reads.** `run_harness_cmd` invokes `std.sys.Process.run` with no timeout, output cap, or process-group abort. `collect_claude_jsonl` uses unbounded `walk_dir` and `std.sys.Fs.read_text`. | `src/harness_usage.blood` | [`SDR-002`](docs/sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `SEC-05` | Medium | **Unbounded single-read / unretried write on Local API.** `api_http.blood` `serve_conn` performs a single `Fs.read_some` without a bounded header/body loop and ignores partial/`WouldBlock` write outcomes. | `src/api_http.blood` | [`SDR-002`](docs/sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `SEC-06` | Low | **Form-encoding and anomaly-shape edge cases.** `parse_params` splits on `=` without percent-decoding, truncating values containing `=`. `api.blood` `ingest_request` buffers an `ingest_anomaly` payload lacking `welford_z`, `ewma_mean`, and `mad_z` (diverging from `ingest.blood` and `docs/api-schema.json`). | `src/api.blood` | [`ADR-002`](docs/adr/ADR-002-1p-toml-and-compact-mcp-payloads.md), [`docs/api-schema.json`](docs/api-schema.json) |

## Operational Hardening Guidance

- Prefer `PACEMAKER_API_UDS` inside a `0700` user-owned directory over `PACEMAKER_API_HTTP_PORT`.
- Always bind `PACEMAKER_METRICS_ADDR` / `prometheus_bind` to loopback (`127.0.0.1:9408`) unless fronted by an authenticated reverse proxy with TLS.
- Keep `state_dir` dedicated to `pacemaker` with permissions `0700` (never `/tmp` shared directories or symlinks).
- Leave `--harness` disabled unless you explicitly intend to run local `agy`/`opencode` CLIs or read `$HOME/.claude/projects`.
- Never place secrets in metric names, label values, alarm names, or `pacemaker.toml` (all except `state_dir` internals may appear in `/v1/*`, `/metrics`, SSE streams, or MCP responses).

## Reporting Vulnerabilities

Do not file public issues with exploit payloads, credential fragments, or private host logs. Report security issues privately to the repository maintainers with:

1. Affected commit or version (`pacemaker --version`), OS, and Blood toolchain version.
2. Exact component (`src/<file>.blood`), reproduction steps, and minimal non-sensitive fixture.
3. Impact assessment relative to the trust boundaries in [`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md).
