# pacemaker client examples

Minimal examples for the `pacemakerd` local API v1. The API speaks plain HTTP/1.1
over a UID-scoped `0700` Unix domain socket (`PACEMAKER_API_UDS`) or loopback
TCP (`PACEMAKER_API_HTTP_PORT`, bound to `127.0.0.1` only).

- Schema: [`docs/api-schema.json`](../docs/api-schema.json)
- Replace `SOCK` or `PORT` with your daemon's configured values.
- Pass labels as form-encoded `l.<key>=<value>` parameters (query string or body).
- `POST` routes return `201 Created` with `{"id": N}`; `DELETE` returns `200 OK` with `{"deleted": N}`.
- `GET /v1/events` streams Server-Sent Events (`data: <json>\n\n`) with `type` values `sample`, `alarm_fired`, or `alarm_cleared`.

## Starting the daemon with the local API

```sh
PACEMAKER_API_UDS=/tmp/pacemaker.sock \
PACEMAKER_API_HTTP_PORT=9407 \
pacemaker --watch --interval-ms 1000 --anomalies-only
```

In `--watch` mode, built-in host series include `host_load_1m`, `host_load_5m`,
`host_load_15m`, `host_cpu_busy_pct`, `host_mem_free_pct`, and `host_swap_used_pct`.

## Python (stdlib, UDS)

```python
import http.client, json, socket

class UDS(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("pacemaker")
        self.path = path
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(self.path)

c = UDS("SOCK")
c.request("GET", "/v1/query?name=host_load_1m&n=5")
body = json.loads(c.getresponse().read())
for ts, value in body["points"]:
    print(ts, value)
```

## TypeScript (Node 18+, loopback HTTP)

```ts
const base = "http://127.0.0.1:PORT";
const q = await fetch(`${base}/v1/query?name=cpu&l.core=0&n=5`);
console.log((await q.json()).points);

const a = await fetch(`${base}/v1/alarms`, {
  method: "POST",
  body: "name=cpu&op=gt&threshold=0.9&l.core=0",
});
console.log(await a.json()); // {"id":1} (201 Created)

const ev = await fetch(`${base}/v1/events`); // SSE
for await (const chunk of ev.body!) console.log(Buffer.from(chunk).toString());
```

## Go (stdlib, UDS)

```go
package main

import (
	"context"; "fmt"; "io"; "net"; "net/http"
)

func main() {
	c := &http.Client{Transport: &http.Transport{
		DialContext: func(ctx context.Context, _, _ string) (net.Conn, error) {
			return (&net.Dialer{}).DialContext(ctx, "unix", "SOCK")
		}}}
	r, err := c.Get("http://pacemaker/v1/metrics")
	if err != nil { panic(err) }
	b, _ := io.ReadAll(r.Body)
	fmt.Println(r.StatusCode, string(b))
}
```

## Blood (`pacemaker.client`)

`pacemaker.client` ([`src/client.blood`](../src/client.blood)) is transport-agnostic:

- Build requests with `client_metrics()`, `client_query(name, labels, n)`, `client_subscribe(name, labels)`, `client_unsubscribe(id)`, `client_alarm(name, labels, gt, threshold)`, and `client_delete_alarm(id)`.
- Serialise to HTTP/1.1 bytes with `ClientRequest.to_http(req)` and write them to your UDS or loopback socket.
- Decode replies with `parse_response(raw)`, `parse_points(body)`, and `parse_sse_events(text)`.

For label encoding rules, `client_value_ok(v)` rejects separators, whitespace, and escape characters (`&`, `=`, `?`, `%`, `+`, `#`, `/`, spaces, and newlines).
