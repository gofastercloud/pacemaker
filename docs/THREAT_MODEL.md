# Telltale Threat Model

## Scope & Assets

This threat model covers **Telltale** (`telltale --version`: `0.1.2` per `src/main.blood:39`; Blood `0.0.28`, commit `1836977`) across the daemon (`--once`, `--watch`), 8 CLI verbs + `bench` (9 subcommands), consolidated 5-verb `telltale mcp` (plus legacy 11-tool aliases in `telltale_tools()` at `src/mcp_tools.blood:47`), Local API v1, `GET /v1/capsule`, embedded WebUI, Prometheus `/metrics`, OS/GPU/cgroup v2 probes, opt-in AI harness collectors, and the staged v0.3–v0.5 library modules (OTLP/HTTP JSON receiver & rollup exporter, FinOps/deadman safety vitals, sandbox `telltale-ingest.sock`, `DiskFlightRing`, and edge `rollup_push`).

> **Naming & version note:** Earlier revisions used the name `pacemaker` (`d7c87ff`). Live `src/` modules declare `namespace telltale` and [`package.blood`](../package.blood) sets `entry: "telltale.main"`. Residual version drift exists across `package.blood` (`0.1.0`), `src/daemon.blood:323` (`0.1.0`), `src/mcp_server.blood:8` (`0.1.0`), `src/mcp_tools.blood:87` (`0.3.0`), and `docs/openapi.{yaml,json}` (`0.2.0`).

**Protected assets:**
- Host, GPU, cgroup v2, and custom metric telemetry integrity (snapshots, anomaly baselines, learning state, alarm rules, flight-recorder ring).
- Availability of the monitored host and daemon loop (bounded CPU, memory, file descriptors, disk size, and subprocesses).
- Confidentiality of local user telemetry, runtime configuration, `state_dir` files, and bearer/capability credentials (zero raw prompts, logs, or OAuth tokens collected).
- Control-plane integrity (alarms, rules, snoozes, Learning Mode, capability revocation, deadman latching, pressure state).

**Out of scope:**
- Compromised same-UID local process or host root/kernel attacker.
- Remote network attackers when all TCP listeners stay bound to `127.0.0.1`.

## Trust Boundaries

```mermaid
flowchart TB
    subgraph LocalUser["Trusted: Same-UID Local Caller"]
        CLI["CLI verbs / telltale mcp"]
        App["Local app / agent (SDK)"]
    end
    subgraph Sandbox["Semi-Trusted: Sandboxed Agent (Seatbelt/Landlock/Firecracker)"]
        Worker["Per-worktree capability writer"]
    end
    subgraph UntrustedLocal["Untrusted: Other Local UID"]
        OtherUid["Different UID process"]
    end
    subgraph UntrustedBrowser["Untrusted: Browser / Remote Web Origin"]
        Web["Malicious tab / DNS rebinding"]
    end
    subgraph External["External / OS / Storage Boundaries"]
        Scraper["Prometheus scraper"]
        Otlp["OTLP/HTTP JSON sender / upstream collector"]
        Child["OS/GPU probes · agy / opencode"]
        Fs["state_dir · Claude JSONL · /proc · disk ring"]
    end

    CLI -->|"TB-1: 0700 UDS + peer UID"| Daemon["telltale daemon"]
    OtherUid -->|"TB-1: rejected by mode & UID"| Daemon
    App -->|"TB-2: 127.0.0.1 TCP + CSRF + Bearer"| Daemon
    Web -->|"TB-2: Host / Origin / Sec-Fetch-Site / CSP"| Daemon
    Scraper -->|"TB-3: TELLTALE_METRICS_ADDR"| Metrics["MetricsServer /metrics"]
    Daemon -->|"TB-4: bounded cmd + -- + native FFI"| Child
    Daemon -->|"TB-5: lstat 0700 / AtomicFile 0600"| Fs
    Worker -->|"TB-6: 0600 telltale-ingest.sock (write-only)"| IngestSock["IngestSocketServer"]
    Otlp <-->|"TB-7: JSON-only 415 / loopback / TLS policy"| OtlpMod["OtlpReceiver & OtlpRollupExporter"]
    Daemon -->|"TB-8: O_NOFOLLOW / CRC32 / 4–16 MiB"| Fs
```

## STRIDE Threat Analysis

Ratings reflect **current residual risk at commit `1836977`**, explicitly labelling each control as **Shipped (wired)** or **Staged (unwired)**, noting both verified mitigations and remaining gaps honestly.

| ID | Category | Threat | Control Status | Current Mitigation | Residual Gap | Risk | Ref |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `T-01` | Spoofing / Elevation | Cross-UID local caller connects to UDS API, or UID lookup fails open to `0u32` (root). | **Shipped (wired)** | `current_uid_checked()` fails closed; legacy `current_uid()` returns `API_INVALID_UID`; `0700` UDS mode + `peer.uid()` check in `accept_some_with_hosts`. | None identified. | **Mitigated** | [`SDR-001`](sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) |
| `T-02` | Spoofing | Local attacker swaps UDS path with symlink or rogue listener. | **Shipped (wired)** | `check_uds_mode` explicitly rejects `.Symlink` and non-`S_IFSOCK`; `verify_existing_uds_ok`, `verify_created_uds`, `daemon_call`, and `notify_uds_line_with_uid` verify `lstat` and `peer.uid()`. | Inherent POSIX TOCTOU minimised by dedicated user-owned `0700` dir. | **Low** | [`SDR-001`](sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) |
| `T-03` | Tampering | Malicious web page attempts cross-origin CSRF or DNS rebinding against `127.0.0.1:<port>` (or allowlisted tailnet hosts) or injects script into WebUI. | **Shipped (wired)** | `check_loopback_csrf_with_hosts` validates `Host`, `Origin`, and `Sec-Fetch-Site` and fails closed if `listener_local_port` fails. `TELLTALE_API_ALLOWED_HOSTS` requires auth grants; `TELLTALE_API_TAILNET_READONLY_WEBUI` defaults off and keeps mutations/ingest authenticated. Embedded WebUI enforces strict `WEBUI_CSP`, `nosniff`, and `X-Frame-Options: DENY`. | None on `ApiServer`. | **Mitigated** | [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `T-04` | Tampering | Symlink swap, relaxed permissions, or torn writes corrupt `runtime.state` or `learning.state`. | **Shipped (wired)** | `check_state_dir` enforces non-symlink exact `0700`; `state_write_atomic` uses `0600` `AtomicFile`, `abort()`, and `SyncMode.Ordered`; `state_read_text` rejects symlinks/non-regular files. | `state_read_text` still uses unbounded `Fs.read_text`; snoozes/buffered anomalies remain ephemeral. | **Low** | [`SDR-001`](sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) |
| `T-05` | Tampering | Crafted metric names, labels, or non-finite thresholds collide or inject Prometheus newlines. | **Shipped (wired)** | `MAX_METRIC_NAME_LEN = 128`, `MAX_LABEL_KEY_LEN = 64`, `MAX_LABEL_VALUE_LEN = 256`, `MAX_LABELS_PER_SERIES = 16`, `API_MAX_PARAMS = 64`, `std.url.decode_component`, `is_finite_f64` in ingest/config/`create_alarm`/`parse_cond`, duplicate-key rejection, `prom_escape`, namespace prefix isolation. | Buffered `GET /v1/anomalies` omits `welford_z`/`ewma_mean`/`mad_z` (live SSE includes them). | **Low** | [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `T-06` | Repudiation | Omitted `ts` on `POST /v1/ingest` records `ts_ns = 0`, disrupting ordering, cursors, and runway fits. | **Shipped (wired)** | `resolve_ingest_ts` defaults `0` to injected `now_ns`; `pump_daemon_api_with_hosts` (`src/main.blood:287`) sets `st.ingest.default_ts_ns = now_ns`. | Direct `handle_request` callers outside the daemon loop leave `default_ts_ns = 0u64`, and `api_routes.blood` echoes raw `ts_ns = 0` in the HTTP response / buffered anomaly JSON. | **Low** | [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `T-07` | Info Disclosure | Other local users read `runtime.state`, `learning.state`, or UDS socket metadata. | **Shipped (wired)** | Exact `0700` dir, `0600` state files, `0700` control UDS, `0600` ingest UDS. | None identified. | **Mitigated** | [`SDR-001`](sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) |
| `T-08` | Info Disclosure | Unintended LAN exposure of `/metrics`, or credential leak via harness collectors. | **Shipped (wired)** | Harness collectors are opt-in and touch only public CLI stats / local JSONL. `[[ingest.namespaces]]` enforces SHA-256 grants and scope checks. | `MetricsServer.bind` permits non-loopback `TELLTALE_METRICS_ADDR` without an explicit opt-in guard; zero grants allow unauthenticated loopback reads. | **Medium** | [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `T-09` | Denial of Service | Cardinality or byte-length explosion via high-cardinality labels or long names/params. | **Shipped (wired)** | Bounded caps across `MetricRegistry`, `IngestEngine` (`64`/ns, `256` global), `registry_schema`, `API_MAX_PARAMS = 64`, `METRICS_DEFAULT_MAX_{PROCS,MOUNTS,DIRS} = 64`, `CAPSULE_MAX_BYTES = 512`. | None identified. | **Mitigated** | [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `T-10` | Denial of Service | Hung/verbose child probe or giant Claude JSONL stalls daemon or exhausts RAM. | **Shipped (wired)** | `probe_cmd.blood` / `probe_du.blood` (`5 s`, `256 KiB`, `own_group: true`, `reset_sigpipe: true`, `--`), native zero-fork probes, transient `ENOENT`/`du` exit-1 handling, bounded `harness_usage.blood` (`5 s` / `256 KiB` CLI; `64` files / `1 MiB` file / `4 MiB` total JSONL), `DaemonLoopGate` 10 Hz idle skip. | None identified. | **Mitigated** | [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md), [`ADR-001`](adr/ADR-001-zero-alloc-idle-tick-and-unified-metrics.md) |
| `T-11` | Denial of Service | Slowloris or partial-write TCP/UDS client stalls single-threaded pump loop. | **Shipped (wired)** | Shared `http_wire` + byte-accurate `api_read_request` (`16 KiB` cap, `8 KiB` head, `50 ms` deadlines, `128` retries) across both `ApiServer` and `MetricsServer`. | None identified. | **Mitigated** | [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `T-12` | Denial of Service (Cost) | Verbose MCP tool schemas/responses bloat agent context windows and token spend. | **Shipped (wired)** | Compact 5-verb `telltale mcp` (`serve_mcp_compact`), `<150`-token `GET /v1/capsule` (`CAPSULE_MAX_BYTES = 512`), compact `plan_tool` responses (no duplicated `structuredContent`, default `n=20`). | Legacy 11-tool `telltale_tools()` (`src/mcp_tools.blood:47`, wrapped by `src/mcp_server.blood`) remains for compatibility. | **Low** | [`ADR-002`](adr/ADR-002-1p-toml-and-compact-mcp-payloads.md) |
| `T-13` | Denial of Service / Tampering | OTLP/HTTP JSON receiver hit with Protobuf payloads, huge batches, or duplicate streaming token events inflating usage. | **Staged (unwired)** | JSON-only (`415` on Protobuf/gRPC), `OTLP_MAX_BODY_BYTES = 1 MiB`, `OTLP_MAX_POINTS_PER_REQ = 1024`, bounded LRU `ResponseDedup` (`512`/`4096`), `ActiveRunTable` (`128`/`1024`), 64-bucket `LogHistogram` (`512 B`). | Library module not yet mounted on `POST /v1/metrics` in `api_routes.blood`. | **Low** | [`docs/sdr/INDEX.md`](sdr/INDEX.md) |
| `T-14` | SSRF / Injection / Info Disclosure | Outbound OTLP rollup exporter fooled by spoofed loopback host (`127.0.0.1.evil.test`), IPv6 CRLF injection, cleartext non-loopback bearer leak, or unbounded retry spool. | **Staged (unwired)** | `ot_has_unsafe_uri_byte` runs **before** IPv6 `[::1]` branch; `is_exact_loopback_host`; `validate_transport_policy` rejects bearer over cleartext non-loopback HTTP; bounded FIFO spool (`16`/`32` items, `256`/`512 KiB`, `3`/`8` attempts). | No bundled TLS adapter; `https://` drops cleanly until an external TLS transport is supplied. | **Low** | [`docs/sdr/INDEX.md`](sdr/INDEX.md) |
| `T-15` | Elevation / Tampering / DoS | Compromised sandbox attempts to read metrics, spoof another worktree's namespace, brute-force table position, or stall `telltale-ingest.sock` with a silent peer. | **Staged (unwired)** | Mode `0600` socket, SHA-256 per-worktree capabilities (`>=16` B, max `64`), constant-time full-table scan, `can_read: false`, rejects read/HTTP verbs and CR/LF, zero bytes written back, non-blocking client fds with `5 ms` / `8`-poll deadline, `4096 B` frame cap. | Not yet wired into `main.blood` daemon startup. | **Low** | [`docs/sdr/INDEX.md`](sdr/INDEX.md) |
| `T-16` | Tampering / Info Disclosure | Agent FinOps/safety vitals abused to smuggle raw logs, replay stale heartbeats, skew timestamps backwards, or fail open on invalid config. | **Staged (unwired)** | Zero raw log/prompt storage; `normalise_sha256_hex` enforces exact 64-hex SHA-256; monotonic seq anti-replay; clock regression latches `.ClockRegression` / `clock_regression`; invalid configs fail closed immediately (`.InvalidConfig` / `.Tripped`); sanitised reason codes (`[a-z0-9_]`, `<=48 B`). | Library modules awaiting daemon/API integration. | **Low** | [`docs/sdr/INDEX.md`](sdr/INDEX.md) |
| `T-17` | Tampering / DoS | `DiskFlightRing` symlink attack, torn superblock/slot corruption mid-panic, or unbounded disk growth. | **Staged (unwired)** | `.ReadWriteCreateNoFollow` (`O_NOFOLLOW`) refuses symlinks; fixed size `4–16 MiB` (`slot_bytes` `64..=4096`); dual CRC-32 A/B superblocks; per-slot CRC-32 (`TTR1`); forward post-superblock recovery skips corrupt tail cleanly. | Not yet wired into daemon CLI/config. | **Low** | [`docs/sdr/INDEX.md`](sdr/INDEX.md) |
| `T-18` | Info Disclosure / Policy | Reachable Cloud node accidentally pushes telemetry outbound instead of staying pull-only. | **Staged (unwired)** | `RollupPushConfig.cloud_default()` enforces `PrometheusPull`; `CloudReachable` push is rejected fail-closed; `EdgeUnreachable` / `CiEphemeral` push capped at `60 s`, `256` series, `128 KiB`, `2 s` connect / `100 ms` write deadline. | Not yet wired into daemon CLI/config. | **Low** | [`docs/sdr/INDEX.md`](sdr/INDEX.md) |

## Mitigated Threats (Verified in Code)

- **Shell/command injection in probes:** Eliminated — `notify_uds_line` uses native `std.sys.Unix`; `df -k --` and `du -sk --` pass `--`; `run_cmd_stdout_bounded` uses argv arrays without a shell.
- **Unbounded Prometheus metric explosion:** `MetricsExporter` enforces `64`-entry caps on mounts, dirs, and processes, tracks dropped series in `telltale_metrics_dropped_total`, and emits `0` resets for removed labels (`telltale_metrics_stale_reset_total`).
- **Inflated scrape counters:** `MetricsServer.serve_conn` increments `scrapes_total` strictly on successful `200 OK` `GET /metrics` responses.
- **O(N) MAD window shifting:** `LearningState` uses an O(1) circular ring (`Baseline.write_idx`).
- **Legacy `bsq-` asset leak in WebUI:** Verified absent by `src/webui_tests.blood` (`assert(!html.contains("bsq-"))`).

## Assumptions & Residual Risk Acceptance

- A hostile same-UID process already has full access to the user's files, sockets, and environment variables; Telltale does not defend against same-UID compromise.
- Non-root macOS `ioreg`/`memory_pressure`/`pmset` probes reflect only host-wide metrics available to standard users; missing sources degrade gracefully to `.None`.
- Webhook transport rendering (`src/notify.blood`) is pure formatting with no outbound TLS client, so webhook SSRF is not exposed.
- Outbound OTLP rollup export (`src/otlp_transport.blood`, `src/rollup_push.blood`) must enforce HTTPS via a TLS-terminating proxy or future TLS adapter for any non-loopback collector.
