# telltale client & config examples

Minimal examples for `telltaled` v0.2.0 (`Local API v1` and declarative TOML config). The API speaks plain HTTP/1.1 over a UID-scoped `0700` Unix domain socket (`TELLTALE_API_UDS`) or loopback TCP (`TELLTALE_API_HTTP_PORT`, bound to `127.0.0.1` only).

- Declarative config: [`pacemaker.toml`](pacemaker.toml) (install as `~/.config/telltale/telltale.toml`)
- Agent daemon & MCP setup: [`docs/agent-setup.md`](../docs/agent-setup.md)
- Schema: [`docs/api-schema.json`](../docs/api-schema.json)
- Always place `TELLTALE_API_UDS` inside a non-symlink `0700` state directory (e.g. `$HOME/.local/state/telltale/telltale.sock`), **never** in `/tmp`.
- Keep agent query windows small (`n=10..20`, max `3600`) and prefer event alarms or SSE `/v1/events` over polling loops.
- Pass labels as form-encoded `l.<key>=<value>` parameters (query string or body).
- `POST` routes return `201 Created` with `{"id": N}` (`POST /v1/ingest` returns `200`, `POST /v1/learning` returns `202`); `DELETE` returns `200 OK` with `{"deleted": N}`.
- `GET /v1/events` streams Server-Sent Events (`data: <json>\n\n`) with `type` values `sample`, `alarm_fired`, `alarm_cleared`, `rule_fired`, `rule_cleared`, or `ingest_anomaly`.

## Starting the daemon

```sh
STATE_DIR="$HOME/.local/state/telltale"
mkdir -p -m 0700 "$STATE_DIR"

TELLTALE_API_UDS="$STATE_DIR/telltale.sock" \
TELLTALE_METRICS_ADDR="127.0.0.1:9408" \
telltale --watch --state-dir "$STATE_DIR" --learn 24h --anomalies-only
```

Or load [`pacemaker.toml`](pacemaker.toml) (e.g. copied to `~/.config/telltale/telltale.toml`) with `--config`:

```sh
TELLTALE_API_UDS="$STATE_DIR/telltale.sock" \
telltale --watch --config ~/.config/telltale/telltale.toml --anomalies-only
```

In `--watch` mode, built-in host series include `host_load_1m`, `host_load_5m`, `host_load_15m`, `host_cpu_busy_pct`, `host_mem_free_pct`, and `host_swap_used_pct`.

## CLI verbs

```sh
export TELLTALE_API_UDS="$HOME/.local/state/telltale/telltale.sock"
telltale status
telltale query host_load_1m 10
telltale ingest queue_depth 42 env=prod
telltale alarms
telltale snooze 30m --id 2
telltale learn
```

## Python (stdlib, UDS)

```python
import http.client, json, os, socket

class UDS(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("telltale")
        self.path = path
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(self.path)

sock = os.path.expanduser("~/.local/state/telltale/telltale.sock")
c = UDS(sock)
c.request("GET", "/v1/query?name=host_load_1m&n=10")
body = json.loads(c.getresponse().read())
for ts, value in body["points"]:
    print(ts, value)

# Create a predictive runway rule (free memory < 10% projected within 30m)
c = UDS(sock)
rule = "name=mem_runway&combine=and&for_s=30&c0=host_mem_free_pct,runway_lt,10,1800"
c.request("POST", "/v1/alarms/rules", body=rule)
print(json.loads(c.getresponse().read()))  # {"id": ...} (201 Created)
```

## TypeScript (Node 18+, loopback HTTP)

```ts
const base = "http://127.0.0.1:PORT";
const q = await fetch(`${base}/v1/query?name=host_load_1m&n=10`);
console.log((await q.json()).points);

await fetch(`${base}/v1/ingest`, {
  method: "POST",
  body: "name=queue_depth&value=42&type=gauge&l.env=prod",
});

const a = await fetch(`${base}/v1/alarms`, {
  method: "POST",
  body: "name=queue_depth&op=gt&threshold=100&l.env=prod",
});
console.log(await a.json()); // {"id":1} (201 Created)

const ev = await fetch(`${base}/v1/events`); // SSE (avoid polling loops)
for await (const chunk of ev.body!) console.log(Buffer.from(chunk).toString());
```

## Go (stdlib, UDS)

```go
package main

import (
	"context"; "fmt"; "io"; "net"; "net/http"; "os"; "path/filepath"
)

func main() {
	home, _ := os.UserHomeDir()
	sock := filepath.Join(home, ".local", "state", "telltale", "telltale.sock")
	c := &http.Client{Transport: &http.Transport{
		DialContext: func(ctx context.Context, _, _ string) (net.Conn, error) {
			return (&net.Dialer{}).DialContext(ctx, "unix", sock)
		}}}
	r, err := c.Get("http://telltale/v1/status")
	if err != nil { panic(err) }
	b, _ := io.ReadAll(r.Body)
	fmt.Println(r.StatusCode, string(b))
}
```

## Blood (`telltale.client`)

The client SDK ([`src/client.blood`](../src/client.blood)) is transport-agnostic:

- Build requests with `client_metrics()`, `client_query(name, labels, n)`, `client_subscribe(name, labels)`, `client_unsubscribe(id)`, `client_alarm(name, labels, gt, threshold)`, `client_delete_alarm(id)`, `client_ingest(name, labels, value, is_counter, ts_ns)`, `client_push_gauge(...)`, and `client_push_counter(...)`.
- Serialise to HTTP/1.1 bytes with `ClientRequest.to_http(req)` and write them to your UDS or loopback socket.
- Decode replies with `parse_response(raw)`, `parse_points(body)`, and `parse_sse_events(text)`.

For label encoding rules, `client_value_ok(v)` rejects separators, whitespace, and escape characters (`&`, `=`, `?`, `%`, `+`, `#`, `/`, spaces, and newlines).
