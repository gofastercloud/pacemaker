# ADR-001: Zero-Allocation Idle Tick and Unified GPU/Cgroup/Ingest Metrics

- **Status:** Proposed (Carbon review finding against `d7c87ff`)
- **Date:** 2026-12-29
- **Related:** [`ARCHITECTURE.md`](../../ARCHITECTURE.md), [`docs/REQUIREMENTS.md`](../REQUIREMENTS.md) (`FR-09`, `NFR-02`), [`docs/THREAT_MODEL.md`](../THREAT_MODEL.md) (`T-10`)

## Context

In HEAD (`d7c87ff`), `pacemakerd` operates four disconnected metric paths and performs avoidable allocations on idle ticks:

1. **Split-brain platform series (`src/metrics_http.blood`, `src/probe_platform.blood`):** `PacemakerEngine.step` invokes `MetricsServer.poll_once`, which allocates a **transient throwaway `MetricRegistry`** on every tick (even when zero TCP clients are queued), populates it via `record_platform`, and caches only rendered Prometheus text in `srv.platform`. GPU (`pacemaker_gpu_*`), cgroup v2 (`pacemaker_cgroup_*`), and thermal/pressure (`pacemaker_memory_free_pct`, `pacemaker_thermal_warning_level`, `pacemaker_cpu_speed_limit_pct`) series never enter `ApiState.registry` — making them invisible to `GET /v1/metrics`, `GET /v1/query`, alarms, subscriptions, and MCP tools.
2. **Split-brain Prometheus `/metrics` exposition:**
   - `GET /metrics` on `ApiServer` (`src/api.blood`) emits only `IngestEngine.render_prometheus()` (custom pushed gauges/counters plus `pacemaker_ingest_*`).
   - `GET /metrics` on `MetricsServer` (`src/metrics_http.blood`) emits only `MetricsExporter` host metrics, `pacemaker_scrapes_total`, and `srv.platform` — omitting pushed custom metrics and `pacemaker_ingest_*`.
3. **Repeated exposition headers:** `render_platform_prom` (`src/probe_platform.blood`) emits `# HELP` / `# TYPE` per series key rather than once per metric family (unlike `IngestEngine.render_prometheus`, which deduplicates headers).
4. **Idle-slice churn (`src/main.blood`):** Between collection ticks, the daemon loops in `100 ms` slices calling:
   - `api.pump(mut state, my_uid)` — invokes `collect_events`, allocating `Vec<str>` and scanning `st.subs`, `st.alarms`, and `st.adv.evaluate` even when `srv.sse` is empty and no sample arrived.
   - `persist_runtime(...)` — runs full `runtime_encode(state, fcfg)` every `100 ms` even when no API mutation occurred.

## Decision

1. **Single authoritative `ApiState.registry`:**
   - Wire `PacemakerEngine` and `MetricsServer` to accept/share the daemon's `ApiState.registry` via `poll_once_into` instead of allocating a transient `MetricRegistry` in `poll_once`.
   - Record host snapshot gauges (`host_*`), platform probes (`record_platform`: GPU, cgroup v2, thermal/pressure), and external pushed metrics (`IngestEngine`) into the same `ApiState.registry` so every queryable surface (`GET /v1/metrics`, `GET /v1/query`, subscriptions, threshold/runway/composite alarms, MCP tools) sees one consistent truth.
2. **Unified Prometheus `/metrics` exposition:**
   - Expose a single composed renderer serving host scalar/mount/dir/proc gauges, platform series (`pacemaker_gpu_*`, `pacemaker_cgroup_*`, `pacemaker_memory_free_pct`, `pacemaker_thermal_warning_level`, `pacemaker_cpu_speed_limit_pct`), `pacemaker_scrapes_total`, `pacemaker_ingest_*`, and pushed custom metrics on **both** `MetricsServer` `/metrics` and Local API `/metrics`.
   - Emit `# HELP` and `# TYPE` headers exactly once per metric family.
   - Preserve stale-label `0` resets and bounded-cardinality caps (`METRICS_DEFAULT_MAX_{PROCS,MOUNTS,DIRS} = 64`, `INGEST_MAX_SERIES = 256`), and keep incrementing `pacemaker_scrapes_total` strictly on `200 OK` `GET /metrics`.
3. **Zero-allocation idle tick:**
   - **Accept-first probe gating:** In `MetricsServer.poll_once_into`, perform `accept_nonblocking` *before* running `collect_platform_probes()` or formatting Prometheus text. When no scrape client is waiting, return immediately with zero allocations and zero subprocess spawns.
   - **Dirty-bit state persistence:** Track a monotonic `mutation_gen` (or boolean `runtime_dirty`) on `ApiState`, incremented only on mutating API routes (`POST`/`DELETE` for alarms, rules, subscriptions). Call `runtime_encode` and `runtime_save` in `persist_runtime` only when the dirty flag is set.
   - **Event-driven SSE pumping:** Gate `collect_events` on either new registry samples / pending `ingest.pending_events` or active alarm/rule state transitions (and skip SSE frame allocation when `srv.sse.is_empty()` and no alarm evaluation is due).
   - **Reuse pre-sized scratch buffers** on the hot path rather than recreating transient maps/registries per tick.

## Alternatives Considered

- **Keep two separate registries and merge only at scrape time:** Rejected — leaves GPU, cgroup v2, and thermal metrics permanently unqueryable from `GET /v1/query`, alarms, and MCP tools.
- **Run platform probes on every `1 Hz` tick regardless of scrapes:** Rejected — spawns `ioreg`, `memory_pressure`, and `pmset` subprocesses unnecessarily on headless or unscraped daemons.
- **Deduplicate `runtime.state` writes by hashing encoded text:** Rejected — still pays the full `runtime_encode` allocation cost every `100 ms`.

## Consequences

- **Positive:** One consistent metric catalogue across `/v1/*`, `/metrics`, alarms, and MCP; no idle `ioreg`/`pmset` spawns; eliminated per-slice `runtime_encode` and transient `MetricRegistry` allocations; valid deduplicated Prometheus 0.0.4 headers.
- **Trade-offs:** Slightly tighter wiring between `main.blood`, `PacemakerEngine.step`, `ApiState`, and `MetricsServer`; platform gauges remain fresh on scrape ticks and daemon collection ticks (configurable if an alarm targets `pacemaker_gpu_*` or `pacemaker_cgroup_*` without an active scraper).

## Verification Plan

- Unit test asserting `MetricsServer.poll_once_into` with zero pending connections runs 0 platform probes and allocates no registry.
- Unit test asserting a recorded GPU/cgroup/ingest sample appears in both `ApiState.registry` (`GET /v1/metrics`, `GET /v1/query`) and the unified `/metrics` output with exactly one `# HELP`/`# TYPE` block per family.
- Unit test asserting `persist_runtime` skips `runtime_encode` when `dirty == false`, and persists on mutation.
- Zero wall-clock sleeps; verify with `blood check && blood test && bandage audit`.
