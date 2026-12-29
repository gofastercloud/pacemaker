# Pacemaker Threat Model

## Scope & Assets

This threat model covers `pacemaker` v0.1.0 (`pacemaker --once`, `pacemaker --watch` / `pacemakerd`, CLI verbs, `pacemaker mcp`, Local API v1, Prometheus `/metrics`, state persistence, OS/platform probes, and opt-in AI harness collectors) at commit `d7c87ff`.

**Protected assets:**
- Host telemetry integrity (snapshots, anomaly baselines, learning state, alarm rules, ingested custom metrics).
- Availability of the monitored host and `pacemakerd` loop (bounded CPU, memory, file descriptors, and subprocesses).
- Confidentiality of local user telemetry, runtime configuration, and `state_dir` files (no credentials/OAuth tokens are collected).
- Control-plane integrity (creating/deleting alarms, subscriptions, rules, snoozes, restarting Learning Mode, pushing metrics).

**Out of scope:**
- Compromised same-UID local process or host root/kernel attacker.
- Remote network attackers when all TCP listeners stay bound to `127.0.0.1`.

## Trust Boundaries

```mermaid
flowchart TB
    subgraph LocalUser["Trusted: Same-UID Local Caller"]
        CLI["CLI verbs / pacemaker mcp"]
        App["Local app / agent (SDK)"]
    end
    subgraph UntrustedLocal["Untrusted: Other Local UID"]
        OtherUid["Different UID process"]
    end
    subgraph UntrustedBrowser["Untrusted: Browser / Remote Web Origin"]
        Web["Malicious tab / DNS rebinding"]
    end
    subgraph External["External / OS Subprocess Boundary"]
        Scraper["Prometheus scraper"]
        Child["OS probes · agy / opencode"]
        Fs["state_dir · Claude JSONL · /proc"]
    end

    CLI -->|"TB-1: 0700 UDS + peer UID"| Daemon["pacemakerd"]
    OtherUid -->|"TB-1: rejected by mode & UID"| Daemon
    App -->|"TB-2: 127.0.0.1 TCP"| Daemon
    Web -->|"TB-2: CSRF / Host / Origin"| Daemon
    Scraper -->|"TB-3: PACEMAKER_METRICS_ADDR"| Metrics["MetricsServer /metrics"]
    Daemon -->|"TB-4: spawn_io / Process.run"| Child
    Daemon -->|"TB-5: lstat 0700 / AtomicFile 0600"| Fs
```

## STRIDE Threat Analysis

Ratings reflect **current residual risk** at commit `d7c87ff` (before proposed SDR-001/SDR-002/ADR-001/ADR-002 remediations land).

| ID | Category | Threat | Current Mitigation | Residual Gap | Risk | Target |
| --- | --- | --- | --- | --- | --- | --- |
| `T-01` | Spoofing / Elevation | Cross-UID local caller connects to UDS API, or `current_uid()` fails and falls back to `0u32` (root). | `0700` UDS mode + `peer.uid()` check in `accept_some`; `notify_uds_line` fails closed. | `current_uid()` in `src/api_http.blood` returns `0u32` on `Unix.pair`/`peer` error (fail-open to UID 0). | **High** | [`SDR-001`](sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) |
| `T-02` | Spoofing | Local attacker replaces the UDS path with a symlink or rogue listener to intercept CLI/MCP calls or notifications. | `notify_uds_line_with_uid` checks `lstat` (non-symlink, socket) and `peer.uid()`. `ApiServer.start` rejects `s.kind != .Other`. | `daemon_call` (`src/mcp_client.blood`) connects without `lstat` or `peer.uid()` check. `ApiServer.start` does not explicitly differentiate `.Symlink` in errors. | **Medium** | [`SDR-001`](sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) |
| `T-03` | Tampering | Malicious web page issues cross-origin `POST` (form/fetch) or DNS-rebinding attack against `127.0.0.1:<port>` (`POST /v1/ingest`, `/v1/alarms`, `/v1/learning`, `/v1/snooze`, `GET /v1/events`). | `ApiServer.start` binds `127.0.0.1` only. | Neither `api_http.blood` nor `metrics_http.blood` validates `Host`, `Origin`, or `Sec-Fetch-Site`. | **High** | [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `T-04` | Tampering | Symlink swap or relaxed permissions in `state_dir` redirect/corrupt `runtime.state` or `learning.state`; truncated writes leave partial state. | `check_state_dir` enforces non-symlink dir with exact mode `0700`; `state_write_atomic` uses `0600` `AtomicFile`, `abort()`, and `SyncMode.Ordered`; decoders validate headers/fields. | `state_read_text` calls unbounded `Fs.read_text`; snoozes and buffered anomalies are ephemeral (acceptable for v0.1.0, must be documented). | **Low** | [`SDR-001`](sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) |
| `T-05` | Tampering | Crafted metric names, label keys/values, or Prometheus label chars collide (`m{a="b"}` vs `m` + `a=b`) or inject newlines into Prometheus text output. | `validate_metric_name`, `validate_label_key`, duplicate-key rejection, `escape_label_value`, `prom_escape`, `is_finite_f64`, non-negative counter check. | `create_alarm` and `parse_cond` (`src/api.blood`) do not reject non-finite thresholds; `parse_params` splits on `=` without percent-decoding; `escape_label_value` escapes `\r` whereas Prometheus text format only specifies `\\`, `\"`, `\n`. | **Low** | [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `T-06` | Repudiation | Omitted `ts` on `POST /v1/ingest` records `ts_ns = 0`, breaking chronological audit trail, subscription `last_ts` cursors, and runway linear fit. | Explicit `ts` is parsed and validated as `u64`. | `api.blood` `ingest_request`, `client.blood`, and `mcp_tools.blood` default omitted `ts` to `0u64` instead of `Clock.now()`. | **Medium** | [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `T-07` | Info Disclosure | Other local users read `runtime.state`, `learning.state`, or UDS socket metadata. | `0700` dir, `0600` state files, `0700` UDS socket. | None if `SDR-001` closes `current_uid()` fallback. | **Low** | [`SDR-001`](sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) |
| `T-08` | Info Disclosure | OAuth/credential exposure via AI harness collectors, or unintended LAN exposure of `/metrics`. | Harness collectors are opt-in and touch only public CLI stats / local JSONL. | `MetricsServer.bind` permits non-loopback `PACEMAKER_METRICS_ADDR` (e.g. `0.0.0.0`) with no warning or explicit opt-in guard. | **Medium** | [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `T-09` | Denial of Service | Cardinality or byte-length explosion via high-cardinality labels, huge label keys/values, long metric names, or many form params. | `INGEST_MAX_SERIES = 256`, `RegistryConfig.max_series = 10000`, `API_MAX_REQUEST = 16384`, `METRICS_DEFAULT_MAX_{PROCS,MOUNTS,DIRS} = 64`, `API_MAX_ENTRIES = 64`. | No explicit cap on label count per series, metric-name length, label key/value byte length, or form-parameter count. | **Medium** | [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `T-10` | Denial of Service | Hung or verbose child subprocess stalls `pacemakerd` or exhausts RAM; giant Claude JSONL file exhausts RAM. | `src/probe.blood` enforces `5 s` end-to-end deadline, `256 KiB` cap, `own_group: true`, `child.abort()`, and `read_text_bounded`. | `src/harness_usage.blood` `run_harness_cmd` uses unbounded `Process.run`; `collect_claude_jsonl` uses unbounded `walk_dir` and `Fs.read_text`. `poll_once` runs transient registry allocation every tick. | **Medium** | [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md), [`ADR-001`](adr/ADR-001-zero-alloc-idle-tick-and-unified-metrics.md) |
| `T-11` | Denial of Service | Slowloris / silent or partial-write TCP client stalls the single-threaded daemon pump loop. | `metrics_http.blood` uses bounded `recv_http_head_fd` and `send_all_fd` (`50 ms`, `128` retries, `8 KiB` cap). | `api_http.blood` `serve_conn` uses a single unlooped `read_some` and ignores partial/`WouldBlock` write errors. | **Medium** | [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `T-12` | Denial of Service (Cost) | Duplicated verbose MCP responses exhaust agent context windows and double token cost. | `DAEMON_MAX_RESPONSE_BYTES = 4 MiB`; `API_MAX_POINTS = 3600`. | `to_tool_result` duplicates identical JSON in both `content[].text` and `structuredContent`. | **Medium** | [`ADR-002`](adr/ADR-002-1p-toml-and-compact-mcp-payloads.md) |

## Mitigated Threats (Verified in Code)

- **Shell/command injection in probes:** Eliminated in `#9` — `notify_uds_line` uses native `std.sys.Unix` (no `sh -c nc -U`); `df -k --` and `du -sk --` pass `--`; `run_cmd_stdout_bounded` uses argv arrays without a shell.
- **Unbounded Prometheus metric explosion:** `MetricsExporter` enforces `64`-entry caps on mounts, dirs, and processes, tracks dropped series in `pacemaker_metrics_dropped_total`, and emits `0` resets for removed labels (`pacemaker_metrics_stale_reset_total`).
- **Inflated scrape counters:** `MetricsServer.serve_conn` increments `scrapes_total` strictly on successful `200 OK` `GET /metrics` responses.
- **O(N) MAD window shifting:** `LearningState` replaced linear window shifting with an O(1) circular ring (`Baseline.write_idx`) in `#25`.

## Assumptions & Residual Risk Acceptance

- A hostile same-UID process already has full access to the user's files, sockets, and environment variables; `pacemaker` does not defend against same-UID compromise.
- Non-root macOS `ioreg`/`memory_pressure`/`pmset` probes reflect only host-wide metrics available to standard users; missing sources degrade gracefully to `None`.
- Webhook transport rendering (`src/notify.blood`) is currently pure formatting (no outbound TLS client in `pacemaker`), so SSRF is not exposed in v0.1.0; any future outbound webhook sender must introduce an explicit destination allow-list and SSRF threat entry.
