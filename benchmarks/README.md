# Telltale Benchmarks

Reproducible benchmark suite built directly into the standalone binary via `telltale bench`.

It measures **both** honest in-process microbenchmarks and realistic end-to-end workloads, keeping the two strictly separated so memory-only timings are never conflated with socket IPC, HTTP/1.1 parsing, or OS probe latency.

## Quickstart

Build a release binary outside the worktree (to keep git status clean) and run with `--iters 512`:

```sh
blood build --release -o /tmp/telltale
/tmp/telltale bench --iters 512
rm -f /tmp/telltale
```

### Flags

| Flag | Default | Description |
| --- | ---: | --- |
| `--iters N` | `1024` | Iterations per in-process microbenchmark |
| `--series N` | `256` | Distinct metric series for registry, ingest, and UDS benchmarks |
| `--e2e-iters N` | `200` | Live `0700` UDS `POST /v1/ingest` HTTP/1.1 round-trips |
| `--scrape-iters N` | `5` | Live host `TelltaleEngine.step` + loopback `GET /metrics` scrapes |
| `--micro-only` | off | Run only the four in-process microbenchmarks |
| `--e2e-only` | off | Run only the live UDS/HTTP and host scrape benchmarks |
| `--json` | off | Emit structured JSON instead of human-readable text |
| `--help`, `-h` | off | Print usage text and exit `0` |

### Cross-Checking Peak RSS with the OS

- **Linux:** `telltale bench` reads kernel `VmHWM` (peak RSS) from `/proc/self/status` (`VmRSS` fallback).
- **macOS:** `telltale bench` tracks the sampled high-water mark via `ps -o rss= -p <pid>`. For kernel-recorded `maximum resident set size`, wrap the run with `/usr/bin/time -l /tmp/telltale bench --iters 512` (or `/usr/bin/time -v` on Linux).

## Benchmark Categories

### 1. In-Process Microbenchmarks (memory-only)

No socket connect/close, UID peer-credential checks, HTTP/1.1 parsing, or OS probe subprocesses:

- **`ring_push`:** `HistoryRing.push` wrap-around writes on a fixed 256-slot ring buffer.
- **`welford_ewma`:** `OnlineSeries.observe` + `Ewma.update` per sample with default ingest parameters.
- **`registry_record_<series>`:** Steady-state `MetricRegistry.record` hot path cycling across `<series>` pre-warmed series (default `256`).
- **`ingest_mad_<series>`:** Full `IngestEngine.ingest` (validation, registry write, Welford, EWMA, and active MAD window scoring) cycling across `<series>` pre-warmed series (default `256`).

### 2. End-to-End Benchmarks (live I/O)

- **`uds_post_ingest_<series>`:** Creates a live mode `0700` Unix domain socket (mode verified), verifies same-UID peer credentials, connects per request with `Connection: close`, sends HTTP/1.1 `POST /v1/ingest` cycling across `<series>` distinct series (default `256`), pumps `ApiServer`, drains the full HTTP reply, closes the fd, and validates HTTP `200 OK` with `"accepted":true`.
- **`host_step_metrics_scrape`:** Runs a live `TelltaleEngine.step` using `SystemProbe` (silent event sink), connects over loopback TCP (`127.0.0.1:0`) to `MetricsServer`, serves `GET /metrics` via `poll_once_into`, drains the Prometheus text exposition payload, and validates HTTP `200 OK`.

## Methodology & Caveats

- **Only HTTP `200 OK` validated responses count:** Throughput (`ops/s` / `req/s`) and latency percentiles (`min`, `p50`, `p95`, `p99`, `max`) include **only** HTTP `200 OK` responses that pass body validation. Any `ok < attempted` marks the row `[INCOMPLETE: N non-200/failed]`, sets `"incomplete": true` in JSON, and exits with status `1`.
- **In-process vs UDS IPC:** In-process figures measure pure in-memory data-structure and maths cost. UDS IPC figures include kernel socket connect/accept/close, `SO_PEERCRED` peer-UID verification, HTTP/1.1 serialisation/parsing, and response framing.
- **Same-process `pump()`:** `uds_post_ingest_<series>` calls `ApiServer.pump()` synchronously in the same process to avoid artificial sleep jitter. A separate process talking to `telltale --watch` will observe additional OS scheduler wake-up latency (idle ticks poll in `100 ms` slices).
- **Timer granularity:** On ARM64 macOS the monotonic clock ticks at ~41.7 ns; sub-100 ns microbenchmark samples can display `0.0us` when rounded to tenths of a microsecond. Microbenchmark `ops/s` uses outer-loop `total_ns`.
- **Host probe cost:** Native zero-fork probes (`statvfs`, `sysctlbyname`, `mach_host_self`, `getloadavg`) cut host-step overhead substantially versus earlier subprocess-heavy runs; remaining latency on macOS comes from platform/directory probes that still invoke subprocesses (`ioreg`, `memory_pressure`, `pmset`, `du`).
- **Default per-namespace quota interaction (post-`ab7b590`):** Namespace isolation enforces a default `64`-series quota per namespace (`INGEST_DEFAULT_NS_MAX_SERIES = 64`). Because `src/bench_e2e.blood` currently pushes all `256` benchmark series under a single namespace (`bench_ext` / `bench_uds`), running `telltale bench` with default `--series 256` at HEAD (`0ff6ec7`) admits `64` series and rejects the remaining series with `429` (`ingest_mad_256 ok=128/512`, `uds_post_ingest_256 ok=64/200`). Pass `--series 64` for a full single-namespace `ok` run, or track sharding the benchmark runner across 4 namespaces (`bench0_`–`bench3_`) in a follow-up.

## Measured Reference Runs

### 1. Post-Rename Release Run (`0ff6ec7`, `telltale bench --iters 512`, macOS 27.3.1 arm64)

Measured with `blood 0.0.25 (store vintage #e480e909)`, `--release` binary (`1,911,934` bytes / `1.82 MiB`), `peak_rss_kib=4240` (`4.14 MiB`, `macos:ps_rss_highwater`):

```text
$ telltale bench --iters 512
telltale bench (os=macos, iters=512, series=256, e2e_iters=200, scrape_iters=5)
peak_rss_kib=4240 (macos:ps_rss_highwater)

== In-Process Microbenchmarks (memory-only; NO UDS/HTTP/IPC/probe I/O) ==
  ring_push  ok=512/512  ops/s=19140186  min=0.0us  p50=0.0us  p95=0.0us  p99=0.0us  max=1.8us
    note: cap=256 wrap-around HistoryRing.push
  welford_ewma  ok=512/512  ops/s=34515302  min=0.0us  p50=0.0us  p95=0.0us  p99=0.0us  max=0.0us
    note: OnlineSeries.observe + Ewma.update
  registry_record_256  ok=512/512  ops/s=5042298  min=0.1us  p50=0.1us  p95=0.2us  p99=0.2us  max=0.4us
    note: steady-state hot path across 256 pre-warmed series
  ingest_mad_256  ok=128/512  ops/s=491441  min=0.7us  p50=0.8us  p95=1.3us  p99=3.0us  max=3.5us  [INCOMPLETE: 384 non-200/failed]
    note: full IngestEngine.ingest + Welford/EWMA/MAD across 256 pre-warmed series

== End-to-End Benchmarks (live 0700 UDS HTTP/1.1 & host probe + /metrics scrape) ==
  uds_post_ingest_256  ok=64/200  ops/s=45779  min=18.4us  p50=19.9us  p95=22.7us  p99=127.0us  max=127.0us  [INCOMPLETE: 136 non-200/failed]
    note: live 0700 UDS HTTP/1.1 POST /v1/ingest across 256 series (same-process pump, Connection: close, dropped=136)
  host_step_metrics_scrape  ok=5/5  ops/s=9  min=86932.6us  p50=99366.3us  p95=121442.7us  p99=121442.7us  max=121442.7us
    note: live TelltaleEngine.step host probe + loopback /metrics scrape (last_bytes=5233, dropped=0)
```

*(Note: `ingest_mad_256` and `uds_post_ingest_256` report `INCOMPLETE` solely due to the single-namespace `64`-series default quota documented above.)*

### 2. Verified Zero-Fork Native Probe Run (`2209af5`, `--iters 512` under active load, `0 dropped`)

Captured immediately prior to the default per-namespace `64`-series quota landing (`1.85 MB` release binary, `4.03 MiB` peak RSS):

| Category | Benchmark | Throughput | Latency | Dropped |
| --- | --- | ---: | --- | ---: |
| In-process | `welford_ewma` | `35.3M ops/s` | — | `0` |
| In-process | `ring_push` | `18.1M ops/s` | — | `0` |
| In-process | `registry_record_256` | `5.27M ops/s` | — | `0` |
| In-process | `ingest_mad_256` | `1.11M ops/s` | `p99 1.2 µs` | `0` |
| Live `0700` UDS E2E | `uds_post_ingest_256` | `54,301 req/s` | `p50 17.7 µs` / `p99 27.9 µs` | `0` |
| Live Host + Scrape | `host_step_metrics_scrape` | `21 ops/s` | `p50 29.2 ms` | `0` |

### 3. Historical Baseline (`c3247c1`, macOS, `iters=1024`, `series=256`, `e2e_iters=200`, `scrape_iters=5`)

Pre-native-probe baseline (`peak_rss_kib=4320` / `4.22 MiB`, `146/146` tests passing, `0 dropped`):

| Category | Benchmark | OK / Attempted | Throughput | Min | p50 | p95 | p99 | Max |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| In-process | `ring_push` | `1024/1024` | `36,247,787 ops/s` | — | `0.0 µs` | — | `0.0 µs` | `1.1 µs` |
| In-process | `welford_ewma` | `1024/1024` | `59,795,620 ops/s` | — | `0.0 µs` | — | `0.0 µs` | — |
| In-process | `registry_record_256` | `1024/1024` | `12,424,621 ops/s` | — | `0.0 µs` | — | `0.0 µs` | `0.1 µs` |
| In-process | `ingest_mad_256` | `1024/1024` | `2,442,940 ops/s` | — | `0.3 µs` | `0.4 µs` | `0.5 µs` | `1.5 µs` |
| Live `0700` UDS E2E | `uds_post_ingest_256` | `200/200` | `71,652 req/s` | `6.6 µs` | `16.7 µs` | `19.0 µs` | `38.6 µs` | `96.0 µs` |
| Live Host + Scrape | `host_step_metrics_scrape` | `5/5` | `19 ops/s` | `45.5 ms` | `51.1 ms` | `55.0 ms` | `55.0 ms` | `55.0 ms` |

*(Last `/metrics` payload in the `c3247c1` scrape run: `last_bytes=4538`, `dropped=0`.)*

## Source Layout

- [`src/bench.blood`](../src/bench.blood) — CLI flag parser, stats/percentile helpers, RSS parsers, text/JSON formatters, and `bench_main`
- [`src/bench_e2e.blood`](../src/bench_e2e.blood) — In-process microbenchmarks, live `0700` UDS `POST /v1/ingest` runner, live `TelltaleEngine.step` + `/metrics` scrape runner, and RSS sampler
- [`src/bench_tests.blood`](../src/bench_tests.blood) — Deterministic unit tests (zero wall-clock sleeps)
- [`src/main.blood`](../src/main.blood) — Dispatches `telltale bench` to `bench_main`
