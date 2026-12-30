# Telltale API Reference

Canonical machine-readable specifications:

- OpenAPI 3.1.0 (JSON): [`docs/openapi.json`](openapi.json) (`https://telltale.bordersquirrel.io/openapi.json`, spec version `0.2.0`)
- OpenAPI 3.1.0 (YAML, Swagger UI / Redoc-ready): [`docs/openapi.yaml`](openapi.yaml) (spec version `0.2.0`)
- JSON Schema 2020-12: [`docs/api-schema.json`](api-schema.json)

`telltaled` (`telltale --watch`, CLI `--version` `0.1.2` per `src/main.blood:39`) is a standalone, zero-third-party-dependency host telemetry daemon written in Blood (`0.0.28`). All request parameters are `application/x-www-form-urlencoded` (query string or body) with labels encoded as `l.<name>=<value>`.

## Transports & Base URLs

| Transport | Configuration | Default / Example | Notes |
| --- | --- | --- | --- |
| Unix Domain Socket (preferred) | `TELLTALE_API_UDS` | `$HOME/.local/state/telltale/telltale.sock` | Mode `0700`, non-symlink, verified fail-closed via `SO_PEERCRED` peer UID. |
| Loopback Local API & WebUI | `TELLTALE_API_HTTP_PORT` | `http://127.0.0.1:9410` | Binds `127.0.0.1` only; enforces `Host`, `Origin`, and `Sec-Fetch-Site` CSRF checks (plus optional exact-match `TELLTALE_API_ALLOWED_HOSTS` and opt-in `TELLTALE_API_TAILNET_READONLY_WEBUI`). |
| Prometheus `MetricsServer` | `TELLTALE_METRICS_ADDR` / `prometheus_bind` | `http://127.0.0.1:9408` | Serves `/metrics` (`text/plain; version=0.0.4`) and plain-text `/healthz`. |

Wire limits: `16,384` bytes max request (`8,192` bytes max header), `64` params per request, `16` concurrent SSE clients, `3,600` points max per query, `64` max subscriptions/alarms/rules/anomalies, `256` max active snoozes, `256` max global custom ingest series (`64` per namespace by default).

## Authentication, Authorisation & Namespace Isolation

- **UDS (`SO_PEERCRED`):** The daemon rejects peers whose kernel-verified UID does not match the daemon owner (or a matching `[[ingest.namespaces]].uids` grant when grants are configured).
- **Bearer auth (`auth_hdr`):** Over loopback HTTP, callers pass `Authorization: Bearer <bearer_cred>`. Credentials are SHA-256 hashed immediately and matched in constant time against `[[ingest.namespaces]].credential_sha256` (plaintext credentials are never persisted or logged).
- **Unconfigured loopback reads:** When zero `[[ingest.namespaces]]` grants exist, unauthenticated loopback `GET /metrics` receives a read-only all-access principal. `GET /healthz`, `GET /`, and `GET /ui` are always public on loopback HTTP.
- **Proxied / tailnet opt-in (default off, fail-closed):** Setting `TELLTALE_API_ALLOWED_HOSTS` (comma-separated exact-match `host:port`) requires at least one `[[ingest.namespaces]]` auth grant and disables the default unauthenticated read fallback. Setting `TELLTALE_API_TAILNET_READONLY_WEBUI=1` (or `true`) explicitly opts into unauthenticated read-only `GET` access to `/`, `/ui`, `/metrics`, `/v1/metrics`, `/v1/query`, `/v1/alarms`, `/v1/alarms/rules`, `/v1/events`, `/v1/anomalies`, and `/v1/capsule` behind allowlisted hosts; all mutations and `POST /v1/ingest` stay strictly authenticated.
- **Namespace format:** Every `POST /v1/ingest` metric name must follow `<namespace>_<name>`, where `<namespace>` matches `[a-z][a-z0-9]{1,23}`. Reserved built-in prefixes (`host_`, `telltale_`, `gpu_`, `cgroup_`, `harness_`, `proc_`, `sys_`) cannot be written by custom ingest (returns `403`).
- **Scopes & filtering:** Grants specify `scopes` (`read`, `write`, `read_write`, or `*`), `uids`, `credential_sha256` (64-char hex SHA-256 digests), and `max_series` (<= `256`). Optional `?namespace=<ns>` filters `GET /metrics`, `GET /v1/metrics`, and `GET /v1/events`.

```toml
[[ingest.namespaces]]
name = "payments"
max_series = 64
scopes = ["read_write"]
uids = [501]
credential_sha256 = ["<64-char-lowercase-sha256-hex-digest>"]
```

## Endpoints

> Composite and predictive runway rules are served at `/v1/alarms/rules` (not `/v1/rules`).

| Method & Path | Auth | Summary | Success |
| --- | --- | --- | --- |
| `GET /healthz` | Public | Liveness check (`JSON` on Local API; `ok\n` on `MetricsServer`). | `200` |
| `GET /`, `GET /ui` | Public | Embedded single-page HTML/CSS/SVG WebUI (`<28 KiB`, `WEBUI_MAX_BYTES = 28672`, strict CSP). | `200` |
| `GET /metrics` | Read | Prometheus exposition 0.0.4; supports `?namespace=`. | `200` |
| `GET /v1/capsule` | Read (`host`) | Compact `<150`-token situational digest (`CAPSULE_MAX_BYTES = 512`). | `200` |
| `GET /v1/status` | Auth | Counts of metrics, subscriptions, alarms, rules, anomalies, and learning state. | `200` |
| `GET /v1/metrics` | Read | Discovered metrics (`name`, `namespace`, `source`, `series`, `label_keys`); supports `?namespace=`. | `200` |
| `GET /v1/query` | Read | Recent `[ts_ns, value]` points (`name`, optional `n` default `60` max `3600`, `l.<name>=<value>`). | `200` |
| `POST /v1/ingest` | Write | Push `<namespace>_<name>` gauge/counter (`value`, optional `type=gauge\|counter`, `ts`, `l.<name>`). | `200` |
| `GET /v1/subscriptions` | Auth | List SSE subscriptions. | `200` |
| `POST /v1/subscriptions` | Auth | Subscribe to future points of a series (`name`, `l.<name>`). | `201` |
| `DELETE /v1/subscriptions/{id}` | Auth | Remove subscription by id. | `200` |
| `GET /v1/alarms` | Auth | List edge-triggered threshold alarms. | `200` |
| `POST /v1/alarms` | Auth | Create threshold alarm (`name`, `op=gt\|lt`, `threshold`, `l.<name>`). | `201` |
| `DELETE /v1/alarms/{id}` | Auth | Remove threshold alarm by id. | `200` |
| `GET /v1/alarms/rules` | Auth | List composite and predictive runway rules. | `200` |
| `POST /v1/alarms/rules` | Auth | Create rule (`name`, `c0..c7`=`metric,op,threshold[,horizon_s]`, `combine=and\|or`, `for_s`, `l.<name>`). | `201` |
| `DELETE /v1/alarms/rules/{id}` | Auth | Remove rule by id. | `200` |
| `GET /v1/snooze` | Auth | List active fingerprint snoozes. | `200` |
| `POST /v1/snooze` | Auth | Mute rule (`ttl_s` `1..2592000`, `fingerprint` or `id`, optional `now` ns). | `201` |
| `DELETE /v1/snooze/{fingerprint}` | Auth | Remove snooze by fingerprint. | `200` |
| `GET /v1/learning` | Auth | Report Learning Mode status (`learning_enabled`, `learning_ready`, `samples`, `remaining_s`). | `200` |
| `POST /v1/learning` | Auth | Schedule Learning Mode window (`secs` `1..2592000`, applied next tick). | `202` |
| `GET /v1/anomalies` | Auth | List up to `64` buffered anomaly events (oldest dropped first). | `200` |
| `GET /v1/events` | Read | SSE stream (`text/event-stream`); supports `?namespace=`. | `200` |

## Error Model

Local API errors return JSON `{"error":"<message>"}`:

| Status | Meaning | Common Causes |
| --- | --- | --- |
| `400` | Bad Request | Missing/invalid param, invalid percent-encoding, missing `<namespace>_` prefix, non-finite value, negative or regressed counter, `runway` missing `horizon_s > 0`, invalid `?namespace=`. |
| `401` | Unauthorized | Missing or malformed `Authorization` header, unknown Bearer cred, invalid `SO_PEERCRED` UID. |
| `403` | Forbidden | Disallowed loopback `Host`/`Origin`/`Sec-Fetch-Site`, write to reserved built-in prefix, missing `read`/`write` scope, unauthorised namespace. |
| `404` | Not Found | Unknown series (`/v1/query`), unknown alarm/rule/snooze id or fingerprint, unknown non-`/v1/` path. |
| `405` | Method Not Allowed | Unsupported HTTP method or unknown `/v1/` route. |
| `413` | Payload Too Large | Request body+headers > `16,384` bytes or headers > `8,192` bytes. |
| `429` | Too Many Requests | Global (`256`) or namespace (`64` default) series cap, entry cap (`64`), or SSE client cap (`16`). |

## Examples (`curl` over UDS & Loopback HTTP)

```sh
SOCK="$HOME/.local/state/telltale/telltale.sock"

# Health & daemon summary over mode 0700 UDS
curl --unix-socket "$SOCK" -sS http://localhost/healthz
curl --unix-socket "$SOCK" -sS http://localhost/v1/status

# List metrics filtered to a namespace
curl --unix-socket "$SOCK" -sS "http://localhost/v1/metrics?namespace=payments"

# Push a custom gauge over UDS (SO_PEERCRED authN/authZ)
curl --unix-socket "$SOCK" -sS -X POST http://localhost/v1/ingest \
  -d "name=payments_queue_depth&value=42&type=gauge&l.env=prod"

# Push a custom counter over loopback HTTP with Bearer auth
cred="<your-bearer-cred>"
curl -sS -X POST http://127.0.0.1:9410/v1/ingest \
  -H "Authorization: Bearer ${cred}" \
  -d "name=payments_requests_total&value=1205&type=counter&l.env=prod"

# Query last 10 points of a labelled series
curl --unix-socket "$SOCK" -sS \
  "http://localhost/v1/query?name=payments_queue_depth&n=10&l.env=prod"

# Create threshold alarm, composite/runway rule, and 30m snooze
curl --unix-socket "$SOCK" -sS -X POST http://localhost/v1/alarms \
  -d "name=host_mem_free_pct&op=lt&threshold=15"
curl --unix-socket "$SOCK" -sS -X POST http://localhost/v1/alarms/rules \
  -d "name=mem_runway&combine=and&for_s=60&c0=host_mem_free_pct,runway_lt,10,1800"
curl --unix-socket "$SOCK" -sS -X POST http://localhost/v1/snooze \
  -d "id=2&ttl_s=1800"

# Restart Learning Mode for 24h & stream SSE filtered to payments
curl --unix-socket "$SOCK" -sS -X POST http://localhost/v1/learning -d "secs=86400"
curl --unix-socket "$SOCK" -N "http://localhost/v1/events?namespace=payments"
```

## Server-Sent Events (`GET /v1/events`)

Connects with `HTTP/1.1 200 OK`, `Content-Type: text/event-stream`, sends an initial `: ok\n\n` heartbeat comment, then emits `data: <json>\n\n` frames:

- `sample`: `{"type":"sample","sub":1,"name":"host_load_1m","ts":...,"value":1.42}`
- `alarm_fired` / `alarm_cleared`: `{"type":"alarm_fired","alarm":2,"name":"host_mem_free_pct","value":12.1,"threshold":15}`
- `rule_fired` / `rule_cleared`: `{"type":"rule_fired","rule":3,"name":"mem_runway","fingerprint":"...","ts":...}`
- `ingest_anomaly`: `{"type":"ingest_anomaly","name":"payments_queue_depth","labels":[...],"ts":...,"value":999,"welford_z":4.2,"ewma_mean":41.5,"mad_z":5.1}`

Buffered `GET /v1/anomalies` stores host `AnomalyEvent` objects and `ingest_anomaly` records (note: the buffered `ingest_anomaly` copy in `src/api_routes.blood:127` currently includes `labels` and omits `welford_z`, `ewma_mean`, and `mad_z`).

## Prometheus Exposition Reference (`/metrics`)

Default cardinality caps on `MetricsExporter`: `64` mounts, `64` watched directories, `64` matched processes. Removed label sets are emitted once with value `0` (stale-label reset).

| Group | Metric Families | Type | Labels |
| --- | --- | --- | --- |
| Host CPU / load | `telltale_cpu_cores`, `telltale_load_1m`, `telltale_load_5m`, `telltale_load_15m`, `telltale_load_per_core`, `telltale_cpu_busy_pct` | gauge | — |
| Host memory / PSI | `telltale_mem_total_mib`, `telltale_mem_avail_mib`, `telltale_mem_free_pct`, `telltale_swap_used_pct`, `telltale_psi_mem_some_avg10` | gauge | — |
| Process capacity | `telltale_proc_count`, `telltale_proc_limit`, `telltale_proc_pressure_pct` | gauge | — |
| Storage & procs | `telltale_disk_free_pct`, `telltale_disk_avail_kib` (`mount`); `telltale_dir_used_mib`, `telltale_dir_max_mib` (`path`); `telltale_proc_rss_kib` (`pid`, `name`) | gauge | shown |
| Exporter health | `telltale_metrics_dropped_total`, `telltale_metrics_stale_reset_total` (gauge); `telltale_scrapes_total` (`MetricsServer` only) | gauge / counter | — |
| Apple Silicon GPU | `telltale_gpu_info` (`model`), `telltale_gpu_device_utilization_pct`, `telltale_gpu_renderer_utilization_pct`, `telltale_gpu_tiler_utilization_pct`, `telltale_gpu_in_use_system_memory_bytes`, `telltale_gpu_alloc_system_memory_bytes`, `telltale_gpu_allocated_pb_bytes`, `telltale_gpu_tiled_scene_bytes`, `telltale_gpu_split_scene_count`, `telltale_gpu_recovery_count` | gauge | `model` on info |
| Linux cgroup v2 | `telltale_cgroup_memory_current_bytes`, `telltale_cgroup_memory_limit_bytes`, `telltale_cgroup_pids_current`, `telltale_cgroup_pids_limit` (gauge); `telltale_cgroup_cpu_usage_seconds_total`, `telltale_cgroup_cpu_user_seconds_total`, `telltale_cgroup_cpu_system_seconds_total`, `telltale_cgroup_cpu_periods_total`, `telltale_cgroup_cpu_throttled_total`, `telltale_cgroup_cpu_throttled_seconds_total` (counter) | gauge / counter | — |
| Pressure & thermal | `telltale_memory_free_pct`, `telltale_thermal_warning_level`, `telltale_cpu_speed_limit_pct` | gauge | — |
| Ingest & auth | `telltale_ingest_accepted_total`, `telltale_ingest_rejected_total`, `telltale_ingest_anomalies_total` (counter); `telltale_ingest_series` (gauge); `telltale_ingest_auth_denied_total` (`reason`: `missing_auth`, `invalid_auth`, `wrong_namespace`, `wrong_scope`, `reserved_prefix`, `invalid_namespace`) | counter / gauge | `reason` on denials |
| Custom external | `<namespace>_<name>` | gauge / counter | up to `16` |

## MCP Tool Cross-Reference (`telltale mcp`)

`telltale mcp` runs the consolidated 5-verb `serve_mcp_compact` catalogue (`telltale_capsule`, `telltale_metrics`, `telltale_ingest`, `telltale_alarm`, `telltale_learn`) over stdio. `plan_tool` in `src/mcp_tools.blood` also accepts all 11 legacy `telltale_*` tool names defined in `telltale_tools()` (`src/mcp_tools.blood:47`):

| MCP Tool | Read-Only | Local API Endpoint(s) | CLI Verb |
| --- | --- | --- | --- |
| `telltale_status` | yes | `GET /v1/status` | `telltale status` |
| `telltale_list_metrics` | yes | `GET /v1/metrics` | — |
| `telltale_query_series` | yes | `GET /v1/query` (default `n=20`) | `telltale query NAME [N] [k=v..]` |
| `telltale_ingest_metric` | no | `POST /v1/ingest` | `telltale ingest NAME VALUE [--counter] [--ts NS] [k=v..]` |
| `telltale_list_anomalies` | yes | `GET /v1/anomalies` | — |
| `telltale_list_alarms` | yes | `GET /v1/alarms` + `GET /v1/alarms/rules` | `telltale alarms` |
| `telltale_create_alarm` | no | `POST /v1/alarms` or `POST /v1/alarms/rules` | — |
| `telltale_delete_alarm` | no | `DELETE /v1/alarms/{id}` or `DELETE /v1/alarms/rules/{id}` | `telltale alarms rm ID [--rule]` |
| `telltale_snooze_alarm` | no | `POST /v1/snooze` | `telltale snooze DURATION (--fp FP \| --id N)` |
| `telltale_learning_status` | yes | `GET /v1/learning` | `telltale learn` |
| `telltale_start_learning` | no | `POST /v1/learning` | `telltale learn DURATION` |
