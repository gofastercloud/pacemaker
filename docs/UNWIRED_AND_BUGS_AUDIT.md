# Unwired Code, Dead Helpers & Bugs Audit

- **Scope:** Read-only call-graph and static audit of all 52 non-test `src/**/*.blood` files (21,216 LOC) at tree `40febc0f71afdd74b375c3a5d6fdd2659ec516dc`.
- **Method:** Full `blood lint --dead` run (Blood `0.0.28`, `#43475fb3`) plus manual inspection of all production entrypoints, transports, auth guards, staged modules, and parsers. Zero `.blood` files modified.
- **Spelling:** Australian English (`en-AU`).

## Executive Summary (`blood lint --dead`)

| Metric | Count |
| --- | ---: |
| Dead definitions (no live caller) | **7** (47 lines) |
| Test-only definitions (`only tests use it`) | **411** (4,058 lines across 30 files) |
| `lint[empty_catch_swallow]` (incl. tests) | 172 |
| `lint[silent_catch]` (incl. tests) | 156 |
| `lint[unwired_export]` | 105 |
| `lint[needless_clone]` | 35 |
| `lint[unmarked_copy]` | 32 |
| `lint[silent_try_discard]` | 15 |
| `lint[swappable_str_params]` | 6 |
| `lint[bool_param_flag]` | 5 |
| `lint[manual_for_else]` / `clone_then_clear` / `clone_in_loop` / `redundant_self_copy` | 3 / 2 / 2 / 2 |
| `lint[unused_fails]` / `lint[unused_needs]` | 1 / 1 |

---

## 1. Unwired Modules, CLI, Routes & Flags (Wire vs Delete)

### 1.1 Dead Definitions (`blood lint --dead`: 7 definitions, 47 lines)

| Definition | Location | Decision | Rationale |
| --- | --- | --- | --- |
| `telltale.ApiServer.accept_all` | `src/main.blood:252` | **Delete** | Superseded by `ApiServer.accept_all_with_hosts` (`src/main.blood:227`); zero callers (only cited in doc comment at `src/main.blood:305`). |
| `telltale.new_session` | `src/mcp_server.blood:5` | **Delete** | Called only by dead `serve_mcp`. Uses legacy 11-tool `telltale_tools()` (`src/mcp_tools.blood:47`). |
| `telltale.serve_mcp` | `src/mcp_server.blood:23` | **Delete** | Replaced by `serve_mcp_compact` (`src/mcp_tools.blood:83`, wired at `src/cli_cmds.blood:163`). **Do not delete the whole file:** `pump_session` (`src/mcp_server.blood:12`) is still called by `src/mcp_tools.blood:96` — relocate `pump_session` into `src/mcp_tools.blood` first. |
| `telltale.SeriesRing.len` | `src/registry_ring.blood:46` | **Delete** | Zero production or test callers (`items.len()` is read directly). |
| `telltale.SeriesRing.oldest` | `src/registry_ring.blood:61` | **Delete** | Zero production or test callers. |
| `telltale.DISK_RING_DEFAULT_BYTES` | `src/ring_disk.blood:9` | **Delete** (or Wire with `ring_disk.blood`) | Unreferenced anywhere, including tests. |
| `telltale.DISK_RING_DEFAULT_SLOT_BYTES` | `src/ring_disk.blood:10` | **Delete** (or Wire with `ring_disk.blood`) | Unreferenced anywhere, including tests. |

### 1.2 Entire Staged / Test-Only Modules (`only tests use it`)

| Module | Test-only defs (lines) | Live callers | Decision | Notes |
| --- | ---: | --- | --- | --- |
| `src/ingest_socket.blood` | 46 (416) | None | **Wire** | Write-only sandbox UDS (`telltale-ingest.sock`) for Seatbelt/Landlock/Firecracker; high security value. Fix stale-socket unlink & pipelined frame handling first (Section 2). |
| `src/otlp_json.blood` | 45 (365) | None (uses `otlp_dedup`, `run_table`) | **Wire** (behind config flag) | Zero-SDK `POST /v1/metrics` OTLP/HTTP JSON receiver. Note path clash with Prometheus `GET /metrics` (different path, distinct method). Fix negative-attribute clamping first. |
| `src/ring_disk.blood` | 41 (407) | None | **Wire** (opt-in `--flight-ring PATH`) | Post-OOM/panic circular disk flight recorder. Must fix corrupt-superblock wipe and swallowed `sync` errors first. |
| `src/finops.blood` | 40 (396) | `deadman.blood` helpers only | **Wire** (or **Delete** if out of scope) | Domain-specific agent FinOps vitals; also holds `finops_sat_add`/`finops_clamp_u64` borrowed by `deadman.blood`. If deferred, extract those two tiny helpers. |
| `src/otlp_transport.blood` | 37 (386) | None | **Wire** with `rollup_push.blood` | Outbound OTLP/HTTP JSON rollup exporter with FIFO spool. Fix `max_attempts` off-by-one and `https://` UX gap. |
| `src/deadman.blood` | 33 (366) | None | **Wire** (or **Delete**) | `RetryLoopDetector` + latched `DeadmanTripwire`. Overlaps conceptually with `pressure.blood` deadman timeout. |
| `src/rollup_push.blood` | 25 (313) | `otlp_transport.blood` only | **Wire** with `otlp_transport.blood` | Edge/CI 60s push mode. Fix `drain_otlp_json` clearing buckets before size check. |
| `src/run_table.blood` | 25 (292) | `otlp_json.blood` only | **Wire** with `otlp_json.blood` | Bounded LRU active-run table. |
| `src/histogram.blood` | 21 (206) | `run_table.blood` only | **Wire** with `otlp_json.blood` | Fixed-bucket log histogram; clean implementation. |
| `src/otlp_dedup.blood` | 20 (234) | `otlp_json.blood` only | **Wire** with `otlp_json.blood` | Streaming `provider_response_id` dedup LRU. |
| `src/notify.blood` | 16 (85) | `alarms.blood` types only | **Delete** (or rewrite) | Unwired webhook/UDS/SSE outbox referencing superseded `AlarmEvent`. Contains CRLF header injection in `render_webhook` (`src/notify.blood:44`). |
| `src/alarms.blood` | 13 (135) | `fingerprint_of` / `alarm_fingerprint` reused by `alarms_advanced.blood` | **Delete** `AlarmEngine` (keep fingerprint helpers) | `AlarmEngine` is superseded by `AdvEngine` (`src/alarms_advanced.blood`). Move `fingerprint_of`/`alarm_fingerprint` into `alarms_advanced.blood` and delete the rest. |

### 1.3 Partially Unwired Helpers in Wired Modules

| Symbol | Location | Decision | Note |
| --- | --- | --- | --- |
| `telltale.api_setup` | `src/main.blood:149` | **Delete** (update `pacemaker_tests.blood`) | Legacy wrapper around `api_setup_with_hosts(false)` (`src/main.blood:129`); zero production callers. |
| `telltale.pump_daemon_api` | `src/main.blood:305` | **Delete** or keep as facade | Only tests call it; production calls `pump_daemon_api_with_hosts` (`src/main.blood:96`). |
| `telltale.parse_cli_args` | `src/daemon.blood:288` | **Keep** (tiny test facade) or Delete | Prod uses `parse_cli_args_with` (`src/main.blood:23`). |
| `telltale.telltale_tools` | `src/mcp_tools.blood:47` | **Delete** or mark legacy | Only used by dead `new_session` (`src/mcp_server.blood:6`) and `mcp_server_tests.blood` / `capsule_tests.blood`. |
| `telltale.run_local` | `src/mcp_tools.blood:390` | **Keep** (test harness) | Explicitly documented as test/offline helper. |
| `telltale.CAPSULE_MAX_BYTES` | `src/capsule.blood:5` | **Wire** | Defined as `512u64` but never enforced inside `build_capsule_for` (`src/capsule.blood:88`). |
| `telltale.WEBUI_MAX_BYTES` | `src/webui.blood:5` | **Keep** (budget guard in tests) | Enforced by `webui_tests.blood`. |
| `telltale.parse_ps_filtered` | `src/parse_macos.blood:194` | **Delete** | Superseded by `parse_ps_uid_and_filtered` (`src/probe_platform.blood:358`). |
| `telltale.route_metrics_request` | `src/metrics_http.blood:249` | **Delete** | Superseded by `route_metrics_request_authed`. |
| `telltale.MetricsServer.poll_once` | `src/metrics_http.blood:374` | **Delete** | Superseded by `poll_once_into`. |
| `telltale.serve_http_conn` / `serve_http_conn_with_hosts` / `serve_conn` | `src/api_http.blood:273,285,296` | **Keep** or move behind test seam | Prod calls `accept_some_with_hosts` -> `serve_conn_with_guard`. |
| `telltale.check_loopback_csrf` | `src/api_http_guard.blood:337` | **Delete** | Superseded by `check_loopback_csrf_with_hosts`. |
| `telltale.HttpRequest` / `parse_http_request*` | `src/api_http.blood:10,18,29` | **Delete** | Unused in production (replaced by `api_read_request` + `parse_head_meta`). |
| `telltale.AnomalyDetector.evaluate` | `src/anomaly.blood:58` | **Delete** | Prod calls `evaluate_gated` (`src/daemon.blood:141`). |
| `telltale.ApiState.new_at` / `parse_params` | `src/api.blood:67,142` | **Delete** | Prod uses `ApiState.new` + `parse_params_into`. |
| `telltale.IngestEngine.ingest_with_clock` / `apply_default_ingest_ts` / `rewrite_zero_ts_params` | `src/ingest.blood:146,167,365` | **Wire** or **Delete** | `apply_default_ingest_ts` is tested but never called in `api_http.blood` or `api_routes.blood` (ingest defaults `ts_ns == 0` via `default_ts_ns` instead). |
| `telltale.ClientRequest.to_http_with_auth` / `client_metrics_ns` / `client_subscribe` / `client_unsubscribe` / `client_push_counter` / `parse_sse_events` / `parse_points` | `src/client.blood:25,88,130,136,211,248,260` | **Keep** (SDK/client surface) | Clean request/response builders; zero internal callers expected for optional client helpers. |
| `telltale.HistoryRing.len` / `latest` / `oldest` | `src/ring.blood:36,41,56` | **Delete** (or keep for parity) | Test-only accessors. |
| `telltale.AuthDeniedCounters.total` / `MetricsAuthState.has_grants` | `src/ingest_auth.blood:107,157` | **Delete** | Test-only accessors. |
| `telltale.Baseline.mad_value` / `PressureTracker.snapshot` | `src/learning.blood:42`, `src/pressure.blood:131` | **Delete** | Test-only accessors. |

### 1.4 CLI Verbs, Flags, Version Drift & Config Gaps

- **Version drift (4 distinct strings in live `src/`):**
  - `src/main.blood:39`: `"telltale 0.1.2\n"` (authoritative)
  - `src/daemon.blood:323`: `"telltale 0.1.0"` in `usage_text()`
  - `src/mcp_server.blood:8`: `"0.1.0"` (dead `new_session`)
  - `src/mcp_tools.blood:87`: `"0.3.0"` in `serve_mcp_compact`
- **Undocumented CLI flags in `usage_text()` (`src/daemon.blood:323`):**
  - `--z-threshold` (parsed at `src/daemon.blood:255,274`) is missing from usage text.
  - `--opencode-days` (parsed at `src/daemon.blood:237,260`) is missing from usage text.
  - All CLI verbs (`capsule`, `status`, `query`, `ingest`, `alarms`, `snooze`, `learn`, `mcp`) and `bench` (`src/main.blood:7,10`) are omitted from `usage_text()`.
- **Unwired harness telemetry:** `HarnessTracker.poll_if_due` (`src/daemon.blood:149`) emits `HarnessEvent` to stdout only; harness token/cost/quota values are never recorded into `ApiState.registry`, so they are invisible to `/v1/metrics`, `/v1/query`, `/metrics`, and WebUI.
- **Unwired `--once` metrics side effect:** `src/main.blood:46` calls `engine.step(...)` which calls `init_metrics()`, binding `TELLTALE_METRICS_ADDR` if set even though `--once` exits immediately without serving or closing the socket.
- **Benchmark probe mismatch:** `src/main.blood:7` provides `SystemProbe` (subprocess-forking) to `bench_main`, whereas `--once` (`src/main.blood:44`) and `--watch` (`src/main.blood:56`) use `NativeSystemProbe` (zero-fork FFI).
- **`https://` OTLP mismatch:** `validate_transport_policy` (`src/otlp_transport.blood:144`) accepts `https://` URLs with auth credentials, but `push_otlp_http_tcp` (`src/rollup_push.blood:309`) unconditionally rejects all `https://` at send time (fails closed, no TLS).

---

## 2. Bugs, Fail-Open Checks, `let _ =` Discards, Races & Leaks

### 2.1 Prioritised Bugs & Security Findings

| Severity | Category | Location | Finding |
| --- | --- | --- | --- |
| **High** | Fail-open / AuthZ | `src/api_http.blood:157-160`, `src/ingest_auth_crypto.blood:198` | When `TELLTALE_API_TAILNET_READONLY_WEBUI=1` and `TELLTALE_API_ALLOWED_HOSTS` is set (which *requires* `[[ingest.namespaces]]` grants), unauthenticated GET requests to `/v1/metrics`, `/v1/query`, `/v1/alarms`, `/v1/alarms/rules`, `/v1/events`, `/metrics`, `/v1/anomalies`, and `/v1/capsule` receive `AuthPrincipal.loopback_default_read()`, which sets **`all_access: true, can_read: true`**. Remote tailnet callers without a token can read **all custom namespaces**, not just built-in host telemetry. |
| **High** | Bug / Data loss | `src/rollup_push.blood:276-280` | `RollupWindow.drain_otlp_json` clears `w.buckets = []` and resets `w.index` **before** checking `out.len() > ROLLUP_MAX_BODY_BYTES`. Oversized payloads silently discard the entire rollup window. |
| **High** | Bug / Corruption | `src/ring_disk.blood:324-354` | In `DiskFlightRing.open`, if an existing file is `>= 4 MiB` (`DISK_RING_MIN_BYTES`) and both A/B superblocks fail CRC, `pick_superblock` returns `.None` and `open` silently **truncates and wipes** the file instead of failing closed. |
| **High** | Bug / Durability | `src/ring_disk.blood:351,384,386` | `DiskFlightRing.open` and `append` swallow `std.sys.Fs.sync(fd, .Ordered)` failures via `catch { _ => () }` even when `sync_each_write == true`. In `append`, `ring.sb.next_seq` and `wrapped_total` are mutated **before** `write_superblock_ab` succeeds, desynchronising memory state on I/O error. |
| **High** | Bug / Crash | `src/alarms_advanced.blood:263` | `AdvEngine.evaluate` computes `now_ns - since >= r.for_s * NS_PER_S` without checking `now_ns >= since`. Out-of-order timestamps or clock rollback cause `u64` underflow. |
| **High** | Bug / Security | `src/notify.blood:44` | Unwired `render_webhook` interpolates `host`, `path`, and `fingerprint` directly into HTTP headers without rejecting `\r`/`\n` (CRLF header injection). |
| **Medium** | Resource leak | `src/probe_native.blood:339` | `native_macos_mem` calls `mach_host_self()` every tick without caching the port or calling `mach_port_deallocate` (not in `package.blood` FFI). Leaks a Mach send right on Darwin each call. |
| **Medium** | Resource leak | `src/api_http.blood:111-122` | `ApiServer.start` does not close `srv.uds` or unlink `srv.uds_path` if binding or setting non-blocking on `http_port` fails (FD leak + stale socket on disk). |
| **Medium** | Resource leak | `src/api_http.blood:374` | `ApiServer.pump` returns early when `evs.is_empty()`, so disconnected SSE client FDs stay open in `srv.sse` until the next event is emitted. |
| **Medium** | Bug / Auth bypass | `src/api_routes.blood:311` | `create_snooze` accepts a caller-supplied `now` query parameter, allowing API callers to backdate or manipulate snooze expiry relative to wall clock. |
| **Medium** | Bug / Parsing | `src/api_http_guard.blood:366-374` | `parse_head_meta` splits header lines on `:` and reads only `kv[1]` for `Content-Length`, ignoring trailing `:...` segments (e.g. `Content-Length: 10:20` parses as `10`). |
| **Medium** | Bug / AuthZ | `src/alarms_advanced.blood:140` | `rule_fingerprint` hashes only `name` and `conds[i].name`, omitting `op`, `threshold`, `horizon_s`, `labels`, `combine_and`, and `for_s`. Snoozing one rule silently mutes distinct rules sharing the same name/series. |
| **Medium** | Bug / Validation | `src/daemon.blood:274`, `src/config.blood:129` | `--z-threshold` does not validate `is_finite_f64` or `> 0.0` (accepts `NaN`/negative). `config.blood` checks finiteness but not `> 0.0`. `runtime_decode_into` (`src/config.blood:316`) also omits `is_finite` on persisted alarm thresholds. |
| **Medium** | Bug / Data quality | `src/otlp_json.blood:194` | `parse_u64_nonneg` silently clamps negative token attributes (e.g. `"-5"`) to `0u64` instead of rejecting them (unlike `extract_u64_value` at `src/otlp_json.blood:232`). |
| **Medium** | Bug / NaN propagation | `src/harness_usage.blood:38` | `clamp_unit(NaN)` returns `NaN` because `NaN < 0.0` and `NaN > 1.0` are both `false`. `cost_usd` (`src/harness_usage.blood:124`) also omits finiteness checks. |
| **Medium** | Security / Symlink | `src/harness_usage.blood:343` | `collect_claude_jsonl_bounded` walks `root` with `walk_dir` and reads `.jsonl` files without checking `lstat` for symlinks. |
| **Medium** | Bug / Logic | `src/otlp_transport.blood:316` | `settle_spool_item` starts spooled `attempts` at `1` and drops when `next_attempts >= max_attempts`; with default `max_attempts = 3`, a batch gets only 2 total sends (off-by-one). |
| **Medium** | Bug / Perf regression | `src/metrics_http.blood:393` | `MetricsServer.poll_once_into` calls `collect_platform_probes()` directly on every scrape pass that accepts a client, bypassing `PlatformProbeCache` added in `src/main.blood:88`. |
| **Medium** | Bug / Logic | `src/api_http.blood:367,371` | `ApiServer.pump` calls `accept_some` (dropping `allowed_hosts` and `allow_tailnet_readonly_webui`); `main.blood` works around this via `flush_sse_via_pump` (`srv.uds = -1; srv.http = -1`), which is fragile. |
| **Medium** | Security / Mode check | `src/probe.blood:290-305` | `notify_uds_line_with_uid` verifies `kind == .Other` and peer UID, but omits `S_IFSOCK` and `0700` mode checks performed by `check_uds_mode` (`src/api_http_guard.blood:31`). |
| **Low** | Bug / Memory bound | `src/mcp_client.blood:29-35` | `exchange` calls `read_some` in an unbounded chunk growth loop before checking `buf.len() > DAEMON_MAX_RESPONSE_BYTES`; a single oversized reply allocates past the cap before rejecting. No socket read/write timeout. |
| **Low** | Bug / Parsing | `src/api_routes.blood:373` | `DELETE /v1/snooze/:fp` passes raw `path[11..]` to `unsnooze` without URL decoding. |
| **Low** | Bug / Clock | `src/api.blood:368` | `collect_events` calls `st.adv.evaluate(st.registry, st.adv.latest_ts(st.registry))` instead of `max(latest_ts, st.now_ns)`, stalling `for_s`/snooze expiry when no rule series receive new samples. |
| **Low** | Bug / Overflow | `src/rollup_push.blood:245`, `src/alarms.blood:139` | Unchecked `u64` addition in `due_ns = w.window_start_ns + min_interval * ROLLUP_NS_PER_S` and `r.last_fire_ns + r.cooldown_ns`. |
| **Low** | Bug / Stale socket | `src/ingest_socket.blood:350` | `IngestSocketServer.start` does not check/unlink a stale socket before `listen_with_mode` (unlike `ApiServer.start`). `step_frame_buf` (`src/ingest_socket.blood:278`) drops pipelined bytes after the first `\n`. |
| **Low** | Bug / Parsing | `src/parse_macos.blood:110`, `src/probe_platform.blood:353` | `parse_macos_vm_stat` strips `M` only (not `G`/`K`) and does not clamp `swap_used <= swap_total`. `parse_macos_sysctl_batch_cap` grabs the first positive integer line before checking position. |
| **Low** | Bug / Fallback | `src/metrics_http.blood:321` | `MetricsServer.bind` falls back to `sock_addr.port()` (which is `0` for ephemeral binds) if `local_port` fails. |
| **Low** | Bug / Fragile JSON | `src/ingest_auth_crypto.blood:233`, `src/ingest_auth_crypto.blood:219` | `extract_json_name_field` splits on `"\"name\":\""` (breaks on whitespace; fails closed by dropping SSE events). `target_query_param` does not URL-decode or reject duplicate `?namespace=` params. |
| **Low** | Bug / Deadman | `src/deadman.blood:369` | `heartbeat_checked` calls `let _ = d.tick(now_ns)` for stale claimed timestamps; if still within `startup_grace_ns`, it rejects silently leaving `reason_code: "awaiting_heartbeat"`. |
| **Low** | Perf / DoS | `src/webui_custom.blood:55`, `src/webui.blood:123` | Embedded WebUI polls `/metrics`, `/v1/anomalies`, and per-series `/v1/query` every 5 s (68+ HTTP requests under 64 custom series against single-threaded accept loop). Minor redundant ternary `var lx=pts.length===1?W:W` at `src/webui.blood:123`. |

### 2.2 Notable `let _ =` Discards & Error-Swallowing Hotspots

- **Production `let _ =` discarding non-cleanup errors (`silent_try_discard`: 15 total):**
  - `src/main.blood:339-354` (10 sites): `record_snapshot` silently drops all `st.registry.record(...)` errors (e.g. series-limit exhaustion stops recording host vitals without log/counter).
  - `src/main.blood:88`: discards accepted gauge count from `record_platform_and_unify_prom`.
  - `src/daemon.blood:132,136`: discards `metrics_exporter.update(...)` and `ms.poll_once_into(...)` results.
  - `src/api_http.blood:79,282,299,367,371`: discards `send_all_fd` and `accept_some` / `serve_conn_with_guard` results.
  - `src/mcp_server.blood:17`: discards `session.reply_tool(...)` error.
  - `src/cli_cmds.blood:143`, `src/bench.blood:248,280`, `src/main.blood:33,39`: discard `Stdio.write_out` errors.
  - `src/probe.blood:320`: discards `notify_uds` `write_all` failure.
  - `src/probe_cmd.blood:93`: discards `child.wait()` error after `try_wait` already returned exit status.
  - `src/ring_disk.blood:265,345,348,379`: redundant `let _ =` on `write_at` (errors are converted in `catch`, good).
  - `src/deadman.blood:341,369`, `src/finops.blood:148`, `src/pressure.blood:285`: discard state-machine return values intentionally (minor clarity issue in `deadman.blood:369`).
  - `src/bench_e2e.blood:121,149,301,302`: discard `reg.record`, `eng.ingest`, `send_all_fd`, `poll_once_into` inside benchmark loops.
- **Top production `empty_catch_swallow` files (172 repo-wide):** `src/probe.blood` (22), `src/bench_e2e.blood` (8), `src/api_http_guard.blood` (6), `src/ingest_socket.blood` (5).
- **Top production `silent_catch` files (156 repo-wide):** `src/harness_usage.blood` (30), `src/parse_linux.blood` (13), `src/probe_platform.blood` (12), `src/parse_macos.blood` (12), `src/api_routes.blood` (10), `src/ring_disk.blood` (4), `src/otlp_json.blood` (4).

### 2.3 Races & Concurrency Observations

- Single-threaded `--watch` event loop in `src/main.blood:78-112` avoids data races on `ApiState`/`TelltaleEngine`; `collect_linux_snapshot` (`src/probe.blood:129`) protects `prev_cpu` with `std.sync.Mutex`.
- **Clock rollback / ordering hazards:** `AdvEngine.evaluate` (`src/alarms_advanced.blood:263`, underflow), `api_read_request` (`src/api_http_guard.blood:394`, resets `elapsed_ns = 0` on rollback so trickle peers bypass deadline), `read_ingest_frame_bounded` (`src/ingest_socket.blood:304,312`, same pattern).
- **Multiple `--config` flags:** `find_config_path` (`src/main.blood:15`) reads only the first `--config`; `parse_cli_args_with` silently skips all `--config` flags.

---

## 3. Dead & Duplicate Helpers

### 3.1 Duplicate / Near-Duplicate Helpers

| Pattern | Locations | Consolidation target |
| --- | --- | --- |
| `is_finite` / `is_finite_f64` | `src/config.blood:27`, `src/ingest.blood:55` | Reuse `is_finite_f64` from `src/ingest.blood`. |
| Close FD quiet helpers (5 copies) | `src/api_http.blood:74` (`close_quiet`), `src/bench_e2e.blood:179` (`close_bench_fd`), `src/ingest_socket.blood:350` (`close_ingest_fd`), `src/metrics_http.blood:306` (`close_metrics_fd`), `src/ring_disk.blood:243` (`close_ring_fd`) | Standardise on `std.sys.Fs.close_quiet` / `std.sys.Net.close_quiet` or one shared helper. |
| SHA-256 hex validator/normaliser | `src/deadman.blood:13` (`normalise_sha256_hex`), `src/ingest_auth_crypto.blood:128` (`is_valid_sha256_hex`) | Reuse `is_valid_sha256_hex(raw)` + `.lower()`. |
| Control/whitespace byte checks (4 copies) | `src/rollup_push.blood:79` (`has_ctrl_or_ws`), `src/ingest_auth_crypto.blood:147` (`has_ascii_ws`), `src/otlp_transport.blood:90` (`ot_has_unsafe_uri_byte`), `src/api_http_guard.blood:97` (`bad_authority_char`) | Keep one shared byte-scan helper in `src/http_wire.blood`. |
| Strict port parsing | `src/api_http_guard.blood:87` (`parse_strict_port`), `src/rollup_push.blood:88` (`parse_ep_port`) | Reuse `parse_strict_port`. |
| Loopback host check | `src/api_http_guard.blood:108` (`is_allowed_loopback_host`), `src/otlp_transport.blood:109` (`is_exact_loopback_host`) | Reuse a single exact-match helper. |
| `current_uid_checked` logic | `src/api_http_guard.blood:14`, `src/probe.blood:326` (`notify_uds_line`) | Call `current_uid_checked()` from `notify_uds_line`. |
| `ps` parser | `src/parse_macos.blood:194` (`parse_ps_filtered`), `src/probe_platform.blood:358` (`parse_ps_uid_and_filtered`) | Delete `parse_ps_filtered` (test-only). |
| `du -sk` parser | `src/parse_macos.blood:180` (`parse_du_sk_mib`), `src/probe_du.blood:5` (`parse_du_sk_mib_checked`) | Reuse `parse_du_sk_mib_checked`. |
| LRU victim slot scan | `src/otlp_dedup.blood:154` (`find_lru_dedup_slot`), `src/run_table.blood:140` (`find_lru_run_slot`) | Identical O(n) `last_seq` minimum scan. |
| Circular `Vec` ring buffer push (5 copies) | `src/registry_ring.blood:35`, `src/learning.blood:35`, `src/ingest.blood:204`, `src/deadman.blood:120`, `src/finops.blood:308` | Extract small generic helper if refactored. |
| FIFO `Vec` shift eviction (4 copies) | `src/api.blood:88`, `src/notify.blood:78`, `src/finops.blood:399`, `src/otlp_transport.blood:214` | O(n) rebuild on cap overflow across four modules. |
| `elapsed_since` inline copies | `src/http_wire.blood:94` (canonical), `src/api_http_guard.blood:394`, `src/ingest_socket.blood:304,312` | Call shared `elapsed_since` (make `pub` in `http_wire.blood`). |
| OTLP endpoint parsing (3 variants) | `src/otlp_json.blood:130`, `src/rollup_push.blood:100`, `src/otlp_transport.blood:116` | Unify around `parse_otlp_transport_endpoint`. |
| Built-in prefix list | `src/ingest_auth.blood:17` (`builtin_prefixes`), `src/webui_custom.blood:53` (`BP=[...]`) | Document single source of truth; generate or test parity. |
| Percentile / sort | `src/stats.blood:131` (`percentile`), `src/bench.blood:101` (`pct_sorted_u64`), `src/stats.blood:177` (`window_stats` sorts 4 times) | Fix `window_stats` to reuse the already-sorted slice `s`. |

### 3.2 Targeted Lint Cleanup (`blood lint --dead`)

- `unused_fails`: `src/probe_du.blood:61` (`collect_dirs` declares `fails { TelltaleError }` but never raises it).
- `clone_then_clear`: `src/ingest.blood:378` (`drain_events`) and `src/notify.blood:101` (`drain`) — replace clone+clear with `std.mem.take`.
- `redundant_self_copy`: `src/mcp_tools.blood:201` (`snooze_request`) and `src/mcp_tools.blood:225` (`plan_delete_alarm`).
- `manual_for_else`: `src/parse_macos.blood:207` and `src/probe_platform.blood:379`.
- `bool_param_flag` (5), `swappable_str_params` (6): e.g. `AnomalyDetector.evaluate_gated`, `resolve_conn_principal`, `serve_conn_with_guard`, `accept_some_with_hosts`, `eval_high_gauge`, `render_webhook`, `OtlpReceiver.handle_http`, `state_write_atomic`.

---

## 4. Wave 2B Tasks (<=4 files each, zero overlap)

| ID | Owned files (<=4, disjoint) | Scope & Acceptance Criteria |
| --- | --- | --- |
| **W2B-1** | `src/api_http.blood`, `src/api_http_guard.blood`, `src/api_routes.blood`, `src/api_tests.blood` | Scope `TELLTALE_API_TAILNET_READONLY_WEBUI` principal to built-in read-only (no `all_access` leak of custom namespaces); reject extra `:` in `Content-Length` in `parse_head_meta`; close/unlink `srv.uds` if HTTP listen fails in `ApiServer.start`; remove/gate caller-supplied `now` param in `create_snooze`; URL-decode `DELETE /v1/snooze/:fp`; prune dead SSE FDs on idle pump; pass hosts through `ApiServer.pump`. Add regression tests. |
| **W2B-2** | `src/main.blood`, `src/daemon.blood`, `src/mcp_tools.blood`, `src/mcp_server.blood` | Align versions to `0.1.2` across `main.blood:39`, `daemon.blood:323`, `mcp_tools.blood:87`; document `--z-threshold`, `--opencode-days`, and all CLI verbs/`bench` in `usage_text()`; validate `z_threshold` finite & `> 0.0`; skip `init_metrics()` in `--once` mode; log/count `record_snapshot` failures; move `pump_session` into `mcp_tools.blood` and delete dead `new_session`, `serve_mcp`, `ApiServer.accept_all`, and `api_setup`. |
| **W2B-3** | `src/alarms_advanced.blood`, `src/config.blood`, `src/registry_ring.blood`, `src/api.blood` | Guard `now_ns >= since` in `AdvEngine.evaluate`; include `op`, `threshold`, `horizon_s`, `labels`, `combine_and`, `for_s` in `rule_fingerprint`; pass `max(latest_ts, st.now_ns)` in `collect_events`; enforce `is_finite` in `runtime_decode_into` and `z_threshold > 0.0` in `config.blood`; reuse `is_finite_f64`; delete dead `SeriesRing.len` and `SeriesRing.oldest`. |
| **W2B-4** | `src/probe_native.blood`, `src/probe.blood`, `src/metrics_http.blood`, `src/probe_du.blood` | Cache `mach_host_self()` port in `probe_native.blood` to stop Darwin send-right leaks; enforce `S_IFSOCK` + `0700` mode in `notify_uds_line_with_uid` and reuse `current_uid_checked()`; route `MetricsServer.poll_once_into` through `PlatformProbeCache`; remove `sock_addr.port()` fallback to `0`; drop `unused_fails` in `probe_du.blood:61`. |
| **W2B-5** | `src/harness_usage.blood`, `src/webui.blood`, `src/webui_custom.blood`, `src/cli_cmds.blood` | Fix `NaN` propagation in `clamp_unit` and check `cost_usd` finiteness; reject symlink `.jsonl` files via `lstat` in `collect_claude_jsonl_bounded`; remove redundant `lx=pts.length===1?W:W` in `webui.blood:123`; throttle/batch custom metric queries in `webui_custom.blood`; propagate stdout write errors in `cli_cmds.blood:143`. |
| **W2B-6** | `src/ring_disk.blood`, `src/rollup_push.blood`, `src/otlp_transport.blood`, `src/otlp_json.blood` | Fail closed on corrupt `>= 4 MiB` disk-ring files instead of wiping; surface `sync` errors when `sync_each_write == true`; advance `next_seq` only after `write_superblock_ab` succeeds; delete dead `DISK_RING_DEFAULT_*`; check payload size before clearing `RollupWindow.buckets`; guard `due_ns` overflow; fix `max_attempts` off-by-one in `settle_spool_item`; reject negative attributes in `parse_u64_nonneg`. |
| **W2B-7** | `src/deadman.blood`, `src/finops.blood`, `src/alarms.blood`, `src/notify.blood` | Reject `\r`/`\n` in `render_webhook` (`notify.blood:44`); reuse `is_valid_sha256_hex` in `deadman.blood`; preserve distinct reason code on stale `heartbeat_checked` rejection; guard `cooldown_ns` overflow and avoid full-map clear in `AlarmEngine.observe`; decide final Wire-vs-Delete for `alarms.blood` (keep `fingerprint_of`/`alarm_fingerprint`), `notify.blood`, `deadman.blood`, and `finops.blood`. |
| **W2B-8** | `src/parse_macos.blood`, `src/stats.blood`, `src/capsule.blood`, `src/mcp_client.blood` | Remove test-only duplicate `parse_ps_filtered` (or document public contract); handle `G`/`K` units and clamp `swap_used <= swap_total` in `parse_macos_vm_stat`; fix `window_stats` sorting 4x; enforce `CAPSULE_MAX_BYTES` in `build_capsule_for`; bound `read_some` chunk sizing before allocating past `DAEMON_MAX_RESPONSE_BYTES` in `mcp_client.blood:29`. |

> **Disjointness check:** All 32 files across `W2B-1`..`W2B-8` are unique (zero overlap). Follow-on wiring of `src/ingest_socket.blood` (and any tests referencing deleted `api_setup`/`telltale_tools`) should run in Wave 2C after `W2B-1`..`W2B-8` land.
