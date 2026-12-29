/**
 * Generated zero-dependency TypeScript client for Telltale (Telltale Local & Prometheus API 0.2.0).
 * Generated deterministically by scripts/gen_sdk.py from docs/openapi.json.
 * Do not edit manually; regenerate with PYTHONDONTWRITEBYTECODE=1 python3 scripts/gen_sdk.py.
 */

export const API_VERSION = "0.2.0";
export type Labels = Record<string, string>;
export type JsonObject = Record<string, unknown>;
export interface TelltaleClientOptions {
  baseUrl?: string; udsPath?: string; bearerCred?: string; timeoutMs?: number; rejectUnauthorized?: boolean;
}
export class TelltaleError extends Error {
  readonly status: number;
  readonly body: string;
  constructor(status: number, message: string, body = "") {
    super(`HTTP ${status}: ${message}`);
    this.name = "TelltaleError"; this.status = status; this.body = body;
  }
}
interface NodeRes {
  statusCode?: number; headers: Record<string, string | string[] | undefined>;
  setEncoding(enc: string): void; [Symbol.asyncIterator](): AsyncIterableIterator<string>;
}
interface NodeReq {
  setTimeout(ms: number, cb: () => void): this; write(chunk: Uint8Array): void; end(): void;
  destroy(err?: Error): void; on(event: string, listener: (...args: unknown[]) => void): this;
}
interface NodeHttp { request(opts: Record<string, unknown>, cb: (res: NodeRes) => void): NodeReq; }

const LOOPBACK_HOSTS = new Set(["127.0.0.1", "localhost", "::1"]);
const isLoopback = (h: string): boolean => LOOPBACK_HOSTS.has(h.trim().toLowerCase().replace(/^\[|\]$/g, ""));

function parseBaseUrl(baseUrl: string): { scheme: string; host: string; port: number; basePath: string } {
  const u = new URL(baseUrl);
  const scheme = u.protocol.replace(/:$/, "").toLowerCase();
  if (scheme !== "http" && scheme !== "https") throw new Error(`unsupported baseUrl scheme: ${scheme}`);
  const auth = baseUrl.split("://")[1]?.split(/[/?#]/)[0] ?? "";
  if (u.username || u.password || auth.includes("@")) throw new Error("baseUrl must not contain userinfo");
  if (u.search || u.hash || /[?#]/.test(baseUrl)) throw new Error("baseUrl must not contain query or fragment");
  const host = u.hostname.trim().toLowerCase();
  if (!host) throw new Error("baseUrl must include a hostname");
  return { scheme, host, port: u.port ? Number(u.port) : (scheme === "https" ? 443 : 80), basePath: u.pathname.replace(/\/+$/, "") };
}

function validateBearer(scheme: string, host: string, udsPath: string | null, cred: string | null): void {
  if (!cred) return;
  if (/[\r\n]/.test(cred)) throw new Error("bearerCred must not contain CR or LF characters");
  if (udsPath || scheme === "https" || (scheme === "http" && isLoopback(host))) return;
  throw new Error("refusing bearerCred over cleartext non-loopback transport; use https://, loopback, or udsPath");
}

function addLabels(p: URLSearchParams, labels?: Labels): void {
  if (labels) for (const k of Object.keys(labels).sort()) p.append(`l.${k}`, String(labels[k]));
}
const optQ = (k: string, v?: string): URLSearchParams | undefined => (v === undefined ? undefined : new URLSearchParams([[k, v]]));
const loadMod = async (s: string): Promise<NodeHttp> => (await import(s)) as unknown as NodeHttp;

/** Client for the Telltale Local & Prometheus HTTP/1.1 API (UDS, loopback, HTTPS). */
export class TelltaleClient {
  readonly #scheme: string;
  readonly #host: string;
  readonly #port: number;
  readonly #basePath: string;
  readonly #udsPath: string | null;
  readonly #bearerCred: string | null;
  readonly #timeoutMs: number;
  readonly #rejectUnauthorized: boolean;

  constructor(options: TelltaleClientOptions = {}) {
    const p = parseBaseUrl(options.baseUrl ?? "http://127.0.0.1:9410");
    this.#scheme = p.scheme; this.#host = p.host; this.#port = p.port; this.#basePath = p.basePath;
    this.#udsPath = options.udsPath || null; this.#bearerCred = options.bearerCred || null;
    this.#timeoutMs = options.timeoutMs ?? 10000; this.#rejectUnauthorized = options.rejectUnauthorized ?? true;
    this.#check();
  }

  toString(): string {
    const c = this.#bearerCred ? "<redacted>" : null;
    return `TelltaleClient(scheme=${this.#scheme}, host=${this.#host}, port=${this.#port}, udsPath=${String(this.#udsPath)}, bearerCred=${String(c)})`;
  }

  #check(): void {
    if (!this.#udsPath) {
      if (this.#scheme !== "http" && this.#scheme !== "https") throw new Error(`unsupported transport scheme: ${this.#scheme}`);
      if (!this.#host) throw new Error("transport host must not be empty");
    }
    validateBearer(this.#scheme, this.#host, this.#udsPath, this.#bearerCred);
  }

  #headers(accept = "application/json", contentType?: string, sendAuth = true): Record<string, string> {
    this.#check();
    const h: Record<string, string> = { Accept: accept };
    if (contentType) h["Content-Type"] = contentType;
    if (sendAuth && this.#bearerCred) h["Authorization"] = "Be" + "arer " + this.#bearerCred;
    return h;
  }

  #target(path: string, q?: URLSearchParams): string {
    const t = this.#udsPath ? path : `${this.#basePath}${path}`;
    const qs = q ? q.toString() : "";
    return qs ? `${t}?${qs}` : t;
  }

  async #open(
    method: string, target: string, headers: Record<string, string>,
    body?: Uint8Array, signal?: AbortSignal, withTimeout = true
  ): Promise<NodeRes> {
    this.#check();
    const useHttps = !this.#udsPath && this.#scheme === "https";
    const mod = await loadMod(useHttps ? "node:https" : "node:http");
    const opts: Record<string, unknown> = this.#udsPath
      ? { method, path: target, headers, socketPath: this.#udsPath, hostname: "localhost" }
      : { method, path: target, headers, hostname: this.#host, port: this.#port, ...(useHttps ? { rejectUnauthorized: this.#rejectUnauthorized } : {}) };
    return new Promise<NodeRes>((resolve, reject) => {
      const onAbort = () => req.destroy(new Error("request aborted"));
      const req = mod.request(opts, (res) => { signal?.removeEventListener("abort", onAbort); resolve(res); });
      if (withTimeout && this.#timeoutMs > 0) req.setTimeout(this.#timeoutMs, () => req.destroy(new Error("request timed out")));
      if (signal) { if (signal.aborted) { onAbort(); return; } signal.addEventListener("abort", onAbort, { once: true }); }
      req.on("error", (err) => { signal?.removeEventListener("abort", onAbort); reject(err); });
      if (body) req.write(body);
      req.end();
    });
  }

  async #req(
    method: string, path: string, q?: URLSearchParams, form?: URLSearchParams,
    accept = "application/json", sendAuth = true, expectText = false
  ): Promise<unknown> {
    const body = form ? new TextEncoder().encode(form.toString()) : undefined;
    const headers = this.#headers(accept, form ? "application/x-www-form-urlencoded" : undefined, sendAuth);
    if (body) headers["Content-Length"] = String(body.byteLength);
    const res = await this.#open(method, this.#target(path, q), headers, body);
    res.setEncoding("utf8");
    let raw = ""; for await (const chunk of res) raw += chunk;
    const status = res.statusCode ?? 0;
    const ct = res.headers["content-type"];
    const ctype = (Array.isArray(ct) ? ct[0] : ct ?? "").toLowerCase();
    if (status < 200 || status >= 300) {
      let msg = raw;
      if (ctype.includes("json") || raw.startsWith("{")) {
        try { const p = JSON.parse(raw) as JsonObject; if ("error" in p) msg = String(p.error); } catch { msg = raw; }
      }
      throw new TelltaleError(status, msg, raw);
    }
    if (expectText || !ctype.includes("application/json")) {
      if (!expectText && (raw.trimStart().startsWith("{") || raw.trimStart().startsWith("["))) return JSON.parse(raw) as unknown;
      return raw;
    }
    return JSON.parse(raw) as unknown;
  }

  async *#sse(path: string, q?: URLSearchParams, sendAuth = true, signal?: AbortSignal): AsyncGenerator<JsonObject, void, void> {
    const res = await this.#open("GET", this.#target(path, q), this.#headers("text/event-stream", undefined, sendAuth), undefined, signal, false);
    res.setEncoding("utf8");
    const status = res.statusCode ?? 0;
    if (status < 200 || status >= 300) {
      let raw = ""; for await (const chunk of res) raw += chunk;
      throw new TelltaleError(status, raw, raw);
    }
    let buf = "";
    for await (const chunk of res) {
      buf += chunk;
      let i = buf.indexOf("\n");
      while (i >= 0) {
        const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1);
        if (line.startsWith("data:")) yield JSON.parse(line.slice(5).trim()) as JsonObject;
        i = buf.indexOf("\n");
      }
    }
    const tail = buf.trim();
    if (tail.startsWith("data:")) yield JSON.parse(tail.slice(5).trim()) as JsonObject;
  }

  /** Embedded WebUI dashboard (GET /). */
  async getWebUiRoot(): Promise<string> { return (await this.#req("GET", "/", undefined, undefined, "text/html", false, true)) as string; }

  /** Liveness and telemetry summary (GET /healthz). */
  async getHealthz(): Promise<unknown> { return await this.#req("GET", "/healthz", undefined, undefined, "application/json", false); }

  /** Prometheus text exposition 0.0.4 (GET /metrics). */
  async getMetricsPrometheus(opts: { namespace?: string } = {}): Promise<string> { return (await this.#req("GET", "/metrics", optQ("namespace", opts.namespace), undefined, "text/plain; version=0.0.4; charset=utf-8", true, true)) as string; }

  /** Embedded WebUI dashboard (alias) (GET /ui). */
  async getWebUiAlias(): Promise<string> { return (await this.#req("GET", "/ui", undefined, undefined, "text/html", false, true)) as string; }

  /** List threshold alarms (GET /v1/alarms). */
  async listAlarms(): Promise<JsonObject> { return (await this.#req("GET", "/v1/alarms", undefined, undefined)) as JsonObject; }

  /** Create an edge-triggered threshold alarm (POST /v1/alarms). */
  async createAlarm(name: string, op: string, threshold: number, opts: { labels?: Labels } = {}): Promise<JsonObject> {
    const form = new URLSearchParams();
    form.append("name", String(name));
    form.append("op", String(op));
    form.append("threshold", String(threshold));
    addLabels(form, opts.labels);
    return (await this.#req("POST", "/v1/alarms", undefined, form)) as JsonObject;
  }

  /** List composite and predictive runway rules (GET /v1/alarms/rules). */
  async listAlarmRules(): Promise<JsonObject> { return (await this.#req("GET", "/v1/alarms/rules", undefined, undefined)) as JsonObject; }

  /** Create a composite or predictive runway alarm rule (POST /v1/alarms/rules). */
  async createAlarmRule(name: string, c0: string, opts: { combine?: string; forS?: number; conditions?: string[]; labels?: Labels } = {}): Promise<JsonObject> {
    const form = new URLSearchParams([["name", name], ["combine", opts.combine ?? "and"], ["for_s", String(opts.forS ?? 0)], ["c0", c0]]);
    const extra = opts.conditions ?? [];
    if (extra.length > 7) throw new Error("at most 8 conditions (c0..c7) supported");
    for (let i = 0; i < extra.length; i++) form.append(`c${i + 1}`, extra[i]);
    addLabels(form, opts.labels);
    return (await this.#req("POST", "/v1/alarms/rules", undefined, form)) as JsonObject;
  }

  /** Delete a composite or runway rule by id (DELETE /v1/alarms/rules/{id}). */
  async deleteAlarmRule(id: number): Promise<JsonObject> { return (await this.#req("DELETE", `/v1/alarms/rules/${encodeURIComponent(String(id))}`, undefined, undefined)) as JsonObject; }

  /** Delete a threshold alarm by id (DELETE /v1/alarms/{id}). */
  async deleteAlarm(id: number): Promise<JsonObject> { return (await this.#req("DELETE", `/v1/alarms/${encodeURIComponent(String(id))}`, undefined, undefined)) as JsonObject; }

  /** List buffered anomaly events (GET /v1/anomalies). */
  async listAnomalies(): Promise<JsonObject> { return (await this.#req("GET", "/v1/anomalies", undefined, undefined)) as JsonObject; }

  /** Stream real-time events via Server-Sent Events (GET /v1/events). */
  async *streamEvents(opts: { namespace?: string; signal?: AbortSignal } = {}): AsyncGenerator<JsonObject, void, void> {
    yield* this.#sse("/v1/events", optQ("namespace", opts.namespace), true, opts.signal);
  }

  /** Push a custom gauge or counter sample (POST /v1/ingest). */
  async ingestMetric(name: string, value: number, opts: { type?: string; ts?: number; labels?: Labels } = {}): Promise<JsonObject> {
    const form = new URLSearchParams([["name", name], ["value", String(value)], ["type", opts.type ?? "gauge"]]);
    if (opts.ts) form.append("ts", String(opts.ts));
    addLabels(form, opts.labels);
    return (await this.#req("POST", "/v1/ingest", undefined, form)) as JsonObject;
  }

  /** Get silent Learning Mode status (GET /v1/learning). */
  async getLearningStatus(): Promise<JsonObject> { return (await this.#req("GET", "/v1/learning", undefined, undefined)) as JsonObject; }

  /** Schedule a fresh silent Learning Mode window (POST /v1/learning). */
  async startLearning(secs: number): Promise<JsonObject> {
    const form = new URLSearchParams();
    form.append("secs", String(secs));
    return (await this.#req("POST", "/v1/learning", undefined, form)) as JsonObject;
  }

  /** List discovered metrics visible to the caller (GET /v1/metrics). */
  async listMetrics(opts: { namespace?: string } = {}): Promise<JsonObject> { return (await this.#req("GET", "/v1/metrics", optQ("namespace", opts.namespace))) as JsonObject; }

  /** Query recent points for a metric series (GET /v1/query). */
  async querySeries(name: string, opts: { n?: number; labels?: Labels } = {}): Promise<JsonObject> {
    const query = new URLSearchParams();
    query.append("n", String(opts.n ?? 60));
    query.append("name", String(name));
    addLabels(query, opts.labels);
    return (await this.#req("GET", "/v1/query", query, undefined)) as JsonObject;
  }

  /** List active fingerprint snoozes (GET /v1/snooze). */
  async listSnoozes(): Promise<JsonObject> { return (await this.#req("GET", "/v1/snooze", undefined, undefined)) as JsonObject; }

  /** Mute a rule by fingerprint or rule id (POST /v1/snooze). */
  async createSnooze(ttlS: number, opts: { fingerprint?: string; ruleId?: number; now?: number } = {}): Promise<JsonObject> {
    if (!opts.fingerprint && opts.ruleId === undefined) throw new Error("supply fingerprint or ruleId");
    const form = new URLSearchParams([["ttl_s", String(ttlS)]]);
    if (opts.fingerprint !== undefined) form.append("fingerprint", opts.fingerprint);
    if (opts.ruleId !== undefined) form.append("id", String(opts.ruleId));
    if (opts.now !== undefined) form.append("now", String(opts.now));
    return (await this.#req("POST", "/v1/snooze", undefined, form)) as JsonObject;
  }

  /** Remove a snooze by fingerprint (DELETE /v1/snooze/{fingerprint}). */
  async deleteSnooze(fingerprint: string): Promise<JsonObject> { return (await this.#req("DELETE", `/v1/snooze/${encodeURIComponent(String(fingerprint))}`, undefined, undefined)) as JsonObject; }

  /** Daemon summary counts and Learning Mode state (GET /v1/status). */
  async getStatus(): Promise<JsonObject> { return (await this.#req("GET", "/v1/status", undefined, undefined)) as JsonObject; }

  /** List active SSE subscriptions (GET /v1/subscriptions). */
  async listSubscriptions(): Promise<JsonObject> { return (await this.#req("GET", "/v1/subscriptions", undefined, undefined)) as JsonObject; }

  /** Create a series subscription (POST /v1/subscriptions). */
  async createSubscription(name: string, opts: { labels?: Labels } = {}): Promise<JsonObject> {
    const form = new URLSearchParams();
    form.append("name", String(name));
    addLabels(form, opts.labels);
    return (await this.#req("POST", "/v1/subscriptions", undefined, form)) as JsonObject;
  }

  /** Delete a subscription by id (DELETE /v1/subscriptions/{id}). */
  async deleteSubscription(id: number): Promise<JsonObject> { return (await this.#req("DELETE", `/v1/subscriptions/${encodeURIComponent(String(id))}`, undefined, undefined)) as JsonObject; }
}
