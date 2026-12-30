# Performance, First-Party Adoption & LOC Reduction Plan

- **Scope:** Read-only audit of all 52 non-test `src/*.blood` files at tree `fa640b816b2f12c49a51a16dfb4bcc04719c9f7b` (`bordersquirrel_telltale` `0.1.0`, Blood `0.0.28` `#43475fb3`).
- **Constraint:** Zero `.blood` edits performed in this task. All measurements come from direct command runs in this worktree unless explicitly attributed to `benchmarks/README.md`.
- **Related:** [`UNWIRED_AND_BUGS_AUDIT.md`](UNWIRED_AND_BUGS_AUDIT.md), [`ADR-001`](adr/ADR-001-zero-alloc-idle-tick-and-unified-metrics.md), [`ADR-002`](adr/ADR-002-1p-toml-and-compact-mcp-payloads.md), [`benchmarks/README.md`](../benchmarks/README.md).
- **Language:** Australian English (`en-AU`).

---

## 1. Exact `src/` LOC & Tooling Baselines

### 1.1 Exact LOC Count (`src/*.blood`)

| Category | Files | Non-blank LOC | Total LOC |
| --- | ---: | ---: | ---: |
| Non-test production (`src/*.blood`, excl. `*_tests.blood`) | 52 | **13,678** | **14,812** |
| Test files (`src/*_tests.blood`) | 26 | 5,795 | 6,404 |
| **Grand total** | **78** | **19,473** | **21,216** |

Top 20 non-test production files by non-blank LOC:

| Non-blank | Total | File | Non-blank | Total | File |
| ---: | ---: | --- | ---: | ---: | --- |
| 420 | 454 | `src/ingest_socket.blood` | 378 | 399 | `src/probe_platform.blood` |
| 413 | 442 | `src/ring_disk.blood` | 377 | 406 | `src/api_http.blood` |
| 410 | 438 | `src/harness_usage.blood` | 371 | 406 | `src/config.blood` |
| 400 | 435 | `src/finops.blood` | 370 | 400 | `src/deadman.blood` |
| 400 | 429 | `src/probe.blood` | 368 | 413 | `src/otlp_json.blood` |
| 398 | 428 | `src/api_http_guard.blood` | 366 | 415 | `src/ingest_auth.blood` |
| 389 | 419 | `src/otlp_transport.blood` | 363 | 387 | `src/api_routes.blood` |
| 383 | 411 | `src/metrics_http.blood` | 359 | 381 | `src/main.blood` |
| 382 | 415 | `src/ingest.blood` | 353 | 387 | `src/api.blood` |
| 378 | 407 | `src/mcp_tools.blood` | 330 | 356 | `src/pressure.blood` |

*(Remaining 32 production files span 34–328 non-blank LOC; smallest are `src/mcp_server.blood` at 34 nb and `src/mcp_client.blood` at 42 nb.)*

### 1.2 `blood bench` Baseline

Running `blood bench` in this worktree exited with status **`1`**:

```text
bench: no benchmark functions found (expected `bench_*` with signature `fn <name>(mut b: std.perf.Bencher) -> u64`)
```

Telltale currently ships its own runtime harness (`telltale bench` in `src/bench.blood` / `src/bench_e2e.blood`) rather than first-party `blood bench` statistical regression gates. Adding pure `pub fn bench_*(mut b: std.perf.Bencher) -> u64` entrypoints unlocks `--save`/`--compare` CI gates (note `blood bench` forbids `needs`/`fails`).

**Prior reference numbers from [`benchmarks/README.md`](../benchmarks/README.md)** (macOS 27.3.1 arm64, `0ff6ec7`, Blood `0.0.25`, `--release`, `telltale bench --iters 512`, `peak_rss_kib=4240` / `4.14 MiB`):
- In-process: `ring_push` `19.14M ops/s`, `welford_ewma` `34.52M ops/s`, `registry_record_256` `5.04M ops/s`, `ingest_mad_256` `491K ops/s` (`ok=128/512` due to single-namespace 64-series default quota).
- End-to-end: `uds_post_ingest_256` `45,779 req/s`, `p50=19.9 us`, `p99=127.0 us` (`ok=64/200`); `host_step_metrics_scrape` `9 ops/s`, `p50=99.4 ms`.

### 1.3 `blood profile --alloc` Baselines (`apple-arm64`, Blood `0.0.28`)

Measured directly with `blood profile telltale.main --alloc --no-checksum -- <args>` (`mode=hybrid`, `def=ee7c73a7`, `text 1.6 MiB`, `stripped 1.9 MiB`):

| Workload | Wall (med 6+1w) | RSS (instr.) | Allocs | Heap Bytes | B/alloc | Buf Copies | Runtime Sites | Static Relocs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `telltale.main --once` | `4.73 ms` | `2.6 MiB` | **121** | **841.1 KiB** | `7,117.8` | **9** | 15 | 15 |
| `telltale.main --version` | `4.92 ms` | `2.0 MiB` | **6** | **408 B** | `68.0` | **2** | 5 | 15 |

*Note: PMU hardware counters (`insns`/`cycles`/`ipc`/`br-miss`/`l1d`) reported `n/a` in this environment.*

**Top runtime allocation sites (`--once`, 841.1 KiB total):**

| Bytes | Count | Elem | Site |
| ---: | ---: | ---: | --- |
| **815.6 KiB** | 1× | 232 B | `telltale.HistoryRing.new` (`src/ring.blood:18`) — **97.0% of total bytes** |
| 4.4 KiB | 43× | 1 B | `std.Show_for_str` ← `telltale.format_gauge` (`src/metrics_http.blood:88`) |
| 3.0 KiB | 1× | 1 B | `telltale.MetricsExporter.update` (`src/metrics_http.blood:210`) |
| 3.0 KiB | 1× | 1 B | `clone<Str>` ← `telltale.MetricsExporter.update` (`src/metrics_http.blood:212`) |
| 2.0 KiB | 1× | 1 B | `telltale.render_mount_metrics` (`src/metrics_http.blood:145`) |
| 1.5 KiB | 3× | 8 B | `telltale.Baseline.new` (`src/learning.blood:24`) |
| 1.5 KiB | 17× | 1 B | `telltale.format_gauge` (`src/metrics_http.blood:88`) |
| 1.5 / 1.0 / 0.78 / 0.52 KiB | 4× | 1 B | `telltale.render_scalar_metrics` (`src/metrics_http.blood:95-100`) |
| 624 B | 3× | 1 B | `std.bytes.Bytes.with_capacity` (`std/bytes.blood:46`) |
| 592 B | 2× | 1 B | `std.Show_for_str` ← `SystemEventSink` |
| 520 B | 1× | 112 B | `telltale.AnomalyDetector.evaluate_raw` (`src/anomaly.blood:207`) |
| 424 B | 1× | 1 B | `telltale.native_macos_mem` (`src/probe_native.blood:337`) |

**Top runtime allocation sites (`--version`, 408 B total):** `std.os.args` **2× (208 B)** — called twice in `src/main.blood:5` and `src/main.blood:14`; `TelltaleConfig.defaults` (104 B, `src/types.blood:95`); `clone<Buf_Str>` in `parse_cli_args_with` (`src/daemon.blood:295`, 32 B) and `main` (`src/main.blood:23`, 32 B); `Bytes.with_capacity` (32 B).

**Top static allocation relocations (72 objects, 15 `LoopTrap` findings):**
- Telltale: `AnomalyDetector.evaluate_gated` (20 allocs), `ApiServer.pump` (19), `plan_tool` (12), `sha256_pad` (11), `SeriesRing.recent` (10), `parse_file_config` (8), `bench_main` (7), `HarnessTracker.poll_if_due` (6).
- Dependencies/std: `std.text.split` (9 allocs, 6 copies), `std.text.lines` (8), `toml.parser_inline_table_exact` (7), `mcp.dispatch_shared_request` (6, 1 copy), `std.json.doc_spill_loop` (6), `toml.parser_document` (6).
- Largest compiled functions & `LoopTrap` hotspots: `toml.parser_document` (**19,264 B**, frame `3,392 B`, `776` spills, `46` traps, 30× `__blood_trap_bounds`), `std.json.doc_spill_loop` (**8,832 B**, frame `672 B`, `195` spills, `38` traps, 21× `__blood_trap_integer_overflow`), `toml.parser_header_rule` (22× bounds traps), `toml.run_json_stream_flat` (20× bounds traps).

### 1.4 `blood lint --json` Baseline

Total findings: **537** (errors/warnings/advice across 14 rules; zero `.blood` edits made):

| Count | Rule | Count | Rule |
| ---: | --- | ---: | --- |
| 172 | `empty_catch_swallow` | 5 | `bool_param_flag` |
| 156 | `silent_catch` | 3 | `manual_for_else` |
| 105 | `unwired_export` | 2 | `clone_then_clear` |
| 35 | `needless_clone` | 2 | `clone_in_loop` |
| 32 | `unmarked_copy` | 2 | `redundant_self_copy` |
| 15 | `silent_try_discard` | 1 | `unused_fails` (`src/probe_du.blood:61`) |
| 6 | `swappable_str_params` | 1 | `unused_needs` |

---

## 2. 10× Hot-Path Gains

Ordered by measured allocation/CPU impact and complexity win:

| # | Hot Path & Location | Current Cost (Evidence) | Optimisation | Expected Gain |
| --- | --- | --- | --- | --- |
| 1 | `HistoryRing.new` (`src/ring.blood:18`) | Eagerly allocates `3,600 × 232 B = 815.6 KiB` (97.0% of `--once` heap) | Start lazy (`min(cap, 64)`) like `SeriesRing.new`, or skip ring allocation in `--once` | **~30× lower `--once` RSS/bytes** (`841 KiB` → `~25 KiB`) |
| 2 | `MetricsExporter.update` + `format_gauge` (`src/metrics_http.blood:88-212`) | **60 of 121** `--once` allocs (`std.Show_for_str` 43× + `format_gauge` 17×), 4 separate `render_scalar_metrics` allocs, duplicate `3.0 KiB` `last_body.clone()` | Single persistent `std.bytes.Bytes` scratch buffer (`clear()`, `push_str`, `push_u64`/`push_i64`, `write_spare`); swap instead of `clone()` | **~10–20× fewer tick allocs** (`~65` → `0` steady-state) |
| 3 | `window_stats`, `mad`, `robust_z` (`src/stats.blood:116-214`) | O(n²) insertion `sorted_copy`; `window_stats` sorts **4×**, `robust_z` sorts **3×**, `mad` sorts **2×** — called on every `ingest_mad` sample | Sort once into a caller-owned scratch `Vec<f64>`, reuse across `min`/`max`/`p50`/`p95`/`p99`; use `std.sort` / quickselect; replace `st.window` sort per tick with bounded insertion | **~4–10× faster** `window_stats` & `ingest_mad` |
| 4 | `IngestEngine.update_series_stats` (`src/ingest.blood:229,267`) | `let st = eng.states[slot].clone()` clones entire `IngestSeriesState` (incl. `labels` + `window: Vec<f64>`) on every sample | Mutate `eng.states[slot]` in place (remove full-struct clone/write-back) | **~5–10× fewer allocs** on ingest hot path |
| 5 | `TelltaleEngine.step_with_registry` (`src/daemon.blood:133-138`) | `let ms = ms_val.clone()` clones entire `MetricsServer` (auth grants, `prev_*`, `platform`) every tick | Borrow/mutate in place (or store `MetricsServer` directly with `active: bool` / `poll_once_into` taking `mut`) | **0 allocs** per idle tick |
| 6 | `MetricsServer.poll_once_into` (`src/metrics_http.blood:393`) | Calls `collect_platform_probes()` on every accepted scrape, bypassing `PlatformProbeCache` | Route through `PlatformProbeCache` (and keep accept-first gating) | **~10–50× faster** repeated scrapes (eliminates `ioreg`/`pmset` forks) |
| 7 | `MetricRegistry.record` (`src/registry.blood:40`) & `IngestEngine.ingest_with_auth` (`src/ingest.blood:295`) | Re-validates, allocates `format_series_key`, and clones key string on every sample hit; `s.byte(i)` loops (`registry_schema.blood:30,45`, `ingest_auth.blood:38,41,56`) | Use `std.Map.get_view_str` / `ensure_str` (zero-alloc on hit), take `let b: [u8] = s` once before byte scans, keep a fast `name`-only path when `labels.is_empty()` | **~3–8× faster** steady-state `record` |
| 8 | `AdvEngine.evaluate` (`src/alarms_advanced.blood:250`) | Clones every `AdvRule` **twice** per evaluation (`r = e.rules[i].clone()`, `rule_hit(reg, r.clone())`) | Borrow `e.rules[i]` directly (`needless_clone` lint hit at L251) | **0 rule clones** per tick |
| 9 | `OtlpRollupExporter` (`src/otlp_transport.blood:233,245,264`) | `ot_evict_oldest`, `spool_push`, and `apply_export_result` clone the **entire exporter + spool Vec** (up to 16×128 KiB); O(n) shift eviction | Take `mut exp`, replace shift loop with `std.VecDeque.pop_front()`; use `clear()` in `RollupWindow.drain_otlp_json` (`rollup_push.blood:277`) | **~10× faster**, eliminates multi-MiB copy spikes |
| 10 | `ResponseDedup.observe` (`src/otlp_dedup.blood:154,189`) & `ActiveRunTable` (`src/run_table.blood:140`) | O(n) `find_lru_*_slot` scans (`capacity <= 4096`) + `d.entries[slot].clone()` on every hit | Use `pkg/cache` (O(1) LRU/TinyLFU) or intrusive doubly-linked indices + in-place update | **~10–100× faster** at full cache capacity |
| 11 | `crc32_bytes` (`src/ring_disk.blood:89`) | Bit-by-bit loop (8 iterations per byte) | Replace with table-driven `std.hash.crc32` | **~8–12× faster** superblock/slot checksumming |
| 12 | `sha256_bytes` / `bytes_to_hex` (`src/ingest_auth_crypto.blood:23,44,80,99`) | Allocates 64-element `sha256_k()` Vec per hash; `sha256_pad` has **11 static alloc relocs**; byte-by-byte string hex loop | Replace with `std.crypto.sha256` / `crypto.awslc` + `std.enc.hex_str` (and stack `[u8; 32]`) | **~10× faster** auth hashing; 0 temp Vecs |
| 13 | `api_read_request` (`src/api_http_guard.blood:406`) | Byte-by-byte `for i in 0..n { raw.push(buf.byte(i)) }` | Accumulate directly in `std.bytes.Bytes` via `push_bytes(buf.view_of())` | **~5–10× faster** large POST `/v1/ingest` reads |
| 14 | `main` startup (`src/main.blood:5,14`) & `Baseline.new` (`src/learning.blood:24`) | Calls `std.os.args()` **twice** (208 B); allocates 3×64 `f64` vecs (1.5 KiB) when learning is disabled | Call `std.os.args()` once and pass slice; lazily allocate `Baseline.window` on first `observe` | **−33% `--version` allocs**, zero idle baseline heap |

---

## 3. First-Party `std.*` & `pkg/*` Replacements

Already adopted in `package.blood`: `mcp`, `mcp.stdio`, `toml` (transitive `jsonrpc`); in `src/`: `std.json` (72 hits), `std.bytes` (74), `std.num` (81), `std.url` (2), `std.time` (4), `std.text` (18), `std.mem.Arena` (2).

> **Security caveat (`blood guide packages`):** Pure-Blood cryptography and TLS (`std.crypto`, BLAKE3 in `std.hash`, `tls`, `http.tls`, `jwt`) are **early pre-alpha and unaudited** — do not rely on them alone in production. Prefer **`crypto.awslc`** (AWS-LC + Argon2 via FFI) and **`tls.awslc`** (AWS-LC `tls.Tls`) wherever production cryptographic assurance or TLS is required.

| Hand-Rolled Code (`src/` location) | 1P Replacement | `caps` / FFI Impact | Notes & Caveats |
| --- | --- | --- | --- |
| FIPS 180-4 SHA-256, `const_time_eq_str` (`src/ingest_auth_crypto.blood:8-126`) | **`crypto.awslc`** (prod) or `std.crypto.{sha256, hmac_sha256, ct_eq}` | `crypto.awslc`: FFI; `std.crypto`: pure | Deletes ~100 LOC + `sha256_k()` allocs; `std.crypto` is unaudited pre-alpha |
| `bytes_to_hex` (`src/ingest_auth_crypto.blood:99`), `HEX_DIGITS` (`alarms.blood:63`, `deadman.blood:18`) | `std.enc.hex_str` / `std.enc.hex_str_in` | Pure (`std`) | Zero hand-rolled hex tables |
| `crc32_bytes` (`src/ring_disk.blood:89`) | `std.hash.crc32` (in `std/hash_fast.blood`) | Pure (`std`) | Table-driven; matches IEEE 802.3 |
| `decode_param` (`src/api.blood:107`), raw snooze path (`src/api_routes.blood:373`) | `std.enc.percent_decode_*` / `std.url` | Pure (`std`) | Fixes un-decoded `DELETE /v1/snooze/:fp` bug |
| HTTP/1.1 framing, read/write deadlines, CSRF/router, client (`http_wire.blood`, `api_http.blood`, `api_http_guard.blood`, `metrics_http.blood`, `mcp_client.blood`) | **`pkg/http`** (HTTP/1.1 + HTTP/2, routing, SSE, OpenAPI) | `.Clock .Fs .Net .Process .Random .Scheduler` | Largest LOC win (~850–1,350 nb LOC); verify loopback UDS support + 0700 mode checks before swap |
| Outbound HTTPS OTLP push rejection (`src/rollup_push.blood:309`) | **`tls.awslc`** (or `http.tls` with `tls.awslc`) | FFI (AWS-LC) | Resolves `validate_transport_policy` vs `push_otlp_http_tcp` `https://` gap (`UNWIRED_AND_BUGS_AUDIT.md`) |
| OTLP JSON schema/codec & push spool (`otlp_json.blood`, `otlp_transport.blood`, `rollup_push.blood`) | **`pkg/otel`** + **`pkg/otel.http`** | `.Clock .Env .Fs .Net .Process .Random .Scheduler .Stdio` | Early packages; verify bounded-spool RSS & `partial_usage` semantics match Telltale contracts |
| Prometheus gauges/histograms (`metrics_http.blood`, `histogram.blood`) | **`pkg/metrics`** | Pure | Early package; evaluate header dedup (`ADR-001`) and zero-alloc rendering |
| `ResponseDedup` / `ActiveRunTable` LRU (`otlp_dedup.blood`, `run_table.blood`) | **`pkg/cache`** (bounded LRU/TinyLFU + TTL) | Pure | Early package; replaces two duplicate O(n) `find_lru_*` scans |
| Retry backoff / scheduling (`http_wire.blood:87`, `otlp_transport.blood`) | **`pkg/schedule`** | Pure | Backoff + jitter; replaces ad-hoc retry loops |
| Per-namespace ingest/request quotas (`ingest_auth.blood`, `api.blood`) | **`pkg/ratelimit`** (token-bucket / GCRA) | Pure | Early package; complements hard series caps |
| Structured logging / stderr prints (`main.blood`, `daemon.blood`) | **`std.Log`** + **`pkg/log`** | Pure / `.Stdio`/`.Fs` | Replaces ad-hoc `Stdio.eprintln` & fixes `silent_try_discard` |
| FIFO `Vec` shift-on-evict (`api.blood:88`, `otlp_transport.blood:237`, `notify.blood:77`, `finops.blood:399`) | **`std.VecDeque<T>`** | Pure (`std`) | O(1) `pop_front()` instead of O(n) rebuild |
| `clone_then_clear` (`ingest.blood:378`, `notify.blood:101`) | **`std.mem.take`** | Pure (`std`) | Removes extra `Vec` allocation on drain |
| `sorted_copy` / `sort_labels` (`stats.blood:116`, `registry_schema.blood:79`) | **`std.sort.sort_by_key`** | Pure (`std`) | O(n) key extraction vs O(n²) swaps |
| Manual path string joins (`config.blood`, `daemon.blood`) | **`std.path`** | Pure (`std`) | Normalised cross-platform paths |
| Property/model tests (`src/*_tests.blood`) | **`pkg/verify`** (`test_deps`) | Test-only | Shrinking property tests for ring wrap, CRC, auth parsing, quota enforcement |

*Note on `pkg/jsonrpc`:* already pinned transitively via `mcp` in `package.lock` (BLAKE3-verified, `deps: []`, `caps: []`).
*Note on `toml` size:* `toml.parser_document` contributes 19.3 KiB + 46 traps; acceptable per `ADR-002`, and only parsed when `--config` is passed.

---

## 4. Idiomatic Blood & Advanced Features Audit

Current production usage counted across all 52 non-test `src/*.blood` files:

| Feature | Current Hits (Prod) | Target Adoption Sites & Action |
| --- | ---: | --- |
| **`std.mem.Arena` / `std.arena.SlabArena`** | 2 hits (1 file: `probe_native.blood:222,257`) | Wrap per-request HTTP/OTLP scratch decoding and `parse_file_config` temporary buffers in `SlabArena` (reset per request/tick; note `SlabGuard` is a `priv linear struct` guaranteeing single `free`). |
| **`linear struct` + `defer` / `errdefer`** | `0` linear, `0` `errdefer`, `7` `defer` (2 files) | **11 prod files** open/hold FDs, sockets, or child processes without `defer`/`errdefer` (`api_http.blood`: 21 I/O sites, 0 defers; `ring_disk.blood`: 5; `metrics_http.blood`: 4; `ingest_socket.blood`: 3; `mcp_client.blood`: 2; `http_wire.blood`: 2; `probe_cmd.blood`: 1). Wrap owned sockets/lockfiles in a `linear struct` + `errdefer close_quiet(move fd)` (fixes `ApiServer.start` FD/stale-socket leak in `api_http.blood:111-122`). |
| **`needs` / `fails` / `layer` (`std.sys.MemFs`)** | **0 `MemFs` hits** (tests & prod) | `src/config.blood`, `src/learning.blood`, `src/harness_usage.blood`, and `src/ring_disk.blood` call `std.sys.Fs` (65 prod hits; 204 test hits on real disk!). Switch filesystem unit tests to `provide { std.sys.MemFs }` (zero temp-dir churn, deterministic I/O fault injection via `Fs.Empty`). Remove `unused_fails` in `src/probe_du.blood:61`. |
| **`std.SecureMap<K, V>`** | **0 hits** | Replace `Map<str, u64>` on **untrusted-key** paths against HashDoS: `MetricRegistry.series_index` (`src/registry.blood:8`), `IngestEngine.series_index` (`src/ingest.blood`), `ResponseDedup.index` (`src/otlp_dedup.blood:108`), `ActiveRunTable.index` (`src/run_table.blood`), `SchemaTable.metrics` (`src/registry_schema.blood:139`), `RollupWindow.index` (`src/rollup_push.blood`). Use `get_view_str` / `ensure_str` / `index_of_slice_opt` for zero-alloc probes (note `SecureMap.new` needs `std.sys.Random`, so add `.Random` to `package.blood` `caps` or pass deterministic `with_key` in tests). |
| **`std.crypto.Secret<T>` / `SecretBytes`** | **0 hits** | Wrap `OtlpExportConfig.bearer: Option<str>` (`src/otlp_transport.blood:48`) and transient `Authorization` header credential bytes (`src/ingest_auth_crypto.blood:157`) in linear `Secret<T>` (heap-boxed, auto-redacted `Show`, explicit `wipe(move s)` via `Wipe`). |
| **`ensures { r => ... }` / `requires`** | **0 hits** | Add postconditions/preconditions on core pure invariants: `ring_capacity_for` (`>= 1`), `disk_ring_slot_index` (`< slot_count`), `clamp_unit` (`>= 0.0 && <= 1.0`, fixing `NaN`!), `finops_sat_add`/`finops_clamp_u64`, `parse_strict_port` (`1..=65535`), `pct` (`<= 100.0`). |
| **`@budget(max_heap_allocs: 0)`** | **0 hits** | Add private `@budget(max_heap_allocs: 0, max_buffer_copies: 0)` test wrappers covering steady-state hot paths after warm-up: `SeriesRing.push`, `OnlineSeries.observe`, `Ewma.update`, `MetricRegistry.record` (existing key), `SecureMap.get_view_str`, idle `MetricsServer.poll_once_into`, and idle `DaemonLoopGate` pump. |
| **`@derive(std.Json)`** | 37 hits (4 files: `types.blood`, `otlp_json.blood`, `learning.blood`, `mcp_tools.blood`) | Replace **93 hand-interpolated JSON lines** across `api_routes.blood` (18), `api.blood` (12), `mcp_tools.blood` (10), `metrics_http.blood` (10), `otlp_transport.blood` (9), `otlp_json.blood` (7), `rollup_push.blood` (7), `cli_cmds.blood` (6), `webui.blood` (6), `capsule.blood` (3), `ingest.blood` (1), `pressure.blood` (1), `alarms_advanced.blood` (1), `finops.blood` (1), `deadman.blood` (1), `histogram.blood` (1), `otlp_dedup.blood` (1), `run_table.blood` (2). Use `@std.Json(omit_empty)` for compact MCP/capsule outputs (`ADR-002`). |
| **`let .Some` / `is` / `??`** | 93 `let .Some`, 214 `is .Variant`, 54 `??` (good base) | Still **43 manual `match ... { .Some`** (22 files) and **47 `.None =>`** arms (24 files), concentrated in `ingest.blood` (5), `config.blood` (4), `alarms_advanced.blood` (3), `api_routes.blood` (3), `ring_disk.blood` (3). Simplify single-arm matches to `let .Some(v) = x else { .. }`, `if x is .Some(v)`, or `??`. |
| **Views / `.clear()` / zero-copy** | **395 `.clone()`** vs only **3 `.clear()`** (`http_wire.blood:117`, `ingest_socket.blood:317`, `api_http_guard.blood:399`) | Top `.clone()` hotspots: `mcp_tools.blood` (42), `otlp_transport.blood` (30), `ingest_auth.blood` (21), `otlp_json.blood` (18), `ingest_socket.blood` (17), `ingest.blood` (17), `config.blood` (15), `daemon.blood` (14), `alarms_advanced.blood` (14), `api.blood` (13), `api_routes.blood` (13). Adopt `view_of()`, `let b: [u8] = s`, `m.get_view_str`, `v.clear()` / `truncate(0)` (never reassign `= []` in loops), and `push_bytes`. |
| **`blood lint` & `blood-lint.json`** | 537 findings (no `blood-lint.json`) | Add root `blood-lint.json` once Wave 2B/3B clears dead/swallow hotspots: fix the 35 `needless_clone`, 32 `unmarked_copy`, 15 `silent_try_discard`, 3 `manual_for_else`, 2 `clone_then_clear`, 2 `clone_in_loop`, 2 `redundant_self_copy`, 1 `unused_fails`, 1 `unused_needs`, plus convert error-swallowing `catch { _ => () }` sites to named errors or explicit logs. |

---

## 5. Projected -25% to -40% LOC Table & Wave 3B Tasks

### 5.1 Non-Test Production LOC Projection (Baseline: **13,678** non-blank LOC)

| Workstream | Conservative Δ | Full 1P Δ | Key Files Affected |
| --- | ---: | ---: | --- |
| Delete dead & superseded code (`AlarmEngine`, `notify.blood`, dead `mcp_server.blood`, legacy `api_http` parsers, unused wrappers) | −380 | −650 | `alarms.blood`, `notify.blood`, `mcp_server.blood`, `api_http.blood`, `main.blood`, `registry_ring.blood` |
| Replace hand-rolled crypto / hex / CRC with `crypto.awslc` (or `std.crypto`) + `std.enc.hex_str` + `std.hash.crc32` | −160 | −210 | `ingest_auth_crypto.blood`, `deadman.blood`, `ring_disk.blood` |
| Replace hand-rolled HTTP/1.1 framing, CSRF/router & client with `pkg/http` (+ `tls.awslc`) | −850 | −1,350 | `http_wire.blood`, `api_http.blood`, `api_http_guard.blood`, `metrics_http.blood`, `rollup_push.blood`, `mcp_client.blood` |
| Replace hand-rolled OTLP / Prometheus codecs with `pkg/otel`, `pkg/otel.http`, `pkg/metrics` | −750 | −1,250 | `otlp_json.blood`, `otlp_transport.blood`, `rollup_push.blood`, `histogram.blood`, `metrics_http.blood` |
| Replace hand-rolled LRU / FIFO / backoff / quotas with `pkg/cache`, `std.VecDeque`, `pkg/schedule`, `pkg/ratelimit` | −380 | −560 | `otlp_dedup.blood`, `run_table.blood`, `finops.blood`, `api.blood` |
| Adopt `@derive(std.Json)` across API, ingest, capsule, alarm, harness, pressure DTOs | −320 | −500 | `api.blood`, `api_routes.blood`, `capsule.blood`, `harness_usage.blood`, `pressure.blood`, `alarms_advanced.blood`, `ingest.blood` |
| Deduplicate helpers & consolidate parsers (`is_finite`, `close_quiet`, `parse_strict_port`, `elapsed_since`, `has_ctrl_or_ws`, `ps`/`du`) | −230 | −350 | `config.blood`, `ingest.blood`, `http_wire.blood`, `parse_macos.blood`, `probe_du.blood`, `probe.blood` |
| Idiomatic Blood cleanup (`let .Some`/`is`/`??`, `std.mem.take`, `std.enc.percent_*`, `std.path`, redundant `.clone()`) | −350 | −600 | Repo-wide across `src/*.blood` |
| **Total Projected Reduction** | **−3,420 (−25.0%)** | **−5,470 (−40.0%)** | **Result: 10,258 → 8,208 non-blank LOC** |

*(Conservative estimate preserves staged modules wired via minimal adapters; Full 1P estimate completes `pkg/http`, `pkg/otel`, `pkg/metrics`, and `pkg/cache` migrations. Verify all third-party/early package edge cases before removing fail-closed security guards.)*

### 5.2 Wave 3B Tasks (Disjoint, `<=4` Owned Files Each)

All tasks target `<=600` non-blank LOC per production file, zero wall-clock sleeps in tests, and `BLOOD_DB=/tmp/bt-<id> blood test` verification.

| ID | Owned Files (disjoint, ≤4) | Scope & Acceptance Criteria |
| --- | --- | --- |
| **W3B-1** | `src/ring.blood`, `src/learning.blood`, `src/main.blood`, `src/daemon.blood` | Lazy `HistoryRing.new` (`min(cap, 64)`) & `Baseline.new`; single `std.os.args()` call in `main`; eliminate `ms_val.clone()` per tick in `daemon.blood:134`. Gate: `blood profile telltale.main --alloc -- --once` drops heap bytes **>90%** (`841 KiB` → `<50 KiB`) and `--version` allocs `6` → `≤4`. |
| **W3B-2** | `src/metrics_http.blood`, `src/stats.blood`, `src/registry.blood`, `src/registry_schema.blood` | Reusable `std.bytes.Bytes` scratch buffer in `MetricsExporter.update` (eliminate 60 allocs + `last_body.clone()`); route `poll_once_into` through `PlatformProbeCache`; single-sort `window_stats`/`robust_z`/`mad` with `std.sort`; `let b: [u8] = s` byte scans + zero-alloc `SecureMap`/`Map` `get_view_str` on `MetricRegistry.record`. Add `@budget(max_heap_allocs: 0)` test wrapper for steady-state hit. |
| **W3B-3** | `src/ingest.blood`, `src/alarms_advanced.blood`, `src/api_http_guard.blood`, `src/http_wire.blood` | Mutate `eng.states[slot]` in place (drop full `IngestSeriesState.clone()` at `ingest.blood:229`); `std.mem.take` in `drain_events`; remove double `AdvRule.clone()` (`alarms_advanced.blood:250`); bulk `Bytes.push_bytes` in `api_read_request` (`api_http_guard.blood:406`); reuse `elapsed_since` & `parse_strict_port`; `errdefer` on socket handles. |
| **W3B-4** | `package.blood`, `src/ingest_auth_crypto.blood`, `src/ingest_auth.blood`, `src/deadman.blood` | Add `.Random` cap (for `SecureMap`) and evaluate `crypto.awslc` vs `std.crypto.{sha256, ct_eq}`; replace `bytes_to_hex` + `HEX_DIGITS` with `std.enc.hex_str`; wrap transient auth credential bytes in linear `std.crypto.Secret<T>` with explicit `wipe(move s)`; delete ~100 LOC of hand-rolled SHA-256. |
| **W3B-5** | `src/otlp_transport.blood`, `src/rollup_push.blood`, `src/otlp_dedup.blood`, `src/run_table.blood` | Take `mut exp` (drop full-exporter clones at `otlp_transport.blood:233,245,264`); wrap `bearer` in `Secret<T>`; `std.VecDeque` FIFO spool; `w.buckets.clear()`/`w.index.clear()` in `drain_otlp_json`; replace O(n) `find_lru_*_slot` with `pkg/cache` (or O(1) LRU); evaluate `tls.awslc` for `https://` OTLP push. |
| **W3B-6** | `src/ring_disk.blood`, `src/api.blood`, `src/api_routes.blood`, `src/capsule.blood` | Replace bit-by-bit `crc32_bytes` with `std.hash.crc32`; `std.VecDeque` for `st.anomalies`; replace hand-interpolated JSON in `api.blood`/`api_routes.blood`/`capsule.blood` with `@derive(std.Json)` (`@std.Json(omit_empty)`); `std.enc.percent_decode_*` for snooze paths; `ensures{}` on `disk_ring_slot_index` and `CAPSULE_MAX_BYTES`. |
| **W3B-7** | `src/config_tests.blood`, `src/learning_tests.blood`, `src/harness_usage_tests.blood`, `src/bench_tests.blood` | Migrate disk-bound unit tests to `provide { std.sys.MemFs }`; add first-party `pub fn bench_*(mut b: std.perf.Bencher) -> u64` microbenchmarks (`ring_push`, `welford_ewma`, `registry_record`, `crc32`, `sha256`) so `blood bench --save/--compare` exits `0`. |
| **W3B-8** | `src/api_http.blood`, `src/probe_cmd.blood`, `src/mcp_client.blood`, `src/ingest_socket.blood` | Add `defer`/`errdefer` cleanup on every owned FD/socket/child handle (closing `ApiServer.start` leak); replace `api_http.blood` legacy parsers (`HttpRequest`/`parse_http_request*`) and scope `pkg/http` migration; add `blood-lint.json` once `needless_clone`/`silent_try_discard` reach zero. |

> **Dependency note:** Land Wave 2B bug/dead-code deletions from [`UNWIRED_AND_BUGS_AUDIT.md`](UNWIRED_AND_BUGS_AUDIT.md) **before** executing `W3B-4`..`W3B-8` so `pkg/*` migrations do not port superseded code. Re-run `blood bench --save baseline` and `blood profile telltale.main --alloc -- --once --save pre-w3b` immediately after `W3B-7` lands.
