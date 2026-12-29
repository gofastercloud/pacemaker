"""Deterministic zero-dependency TypeScript SDK renderer for Telltale OpenAPI specs."""

from __future__ import annotations

from typing import Any

_TS_RESERVED = {"type": "metricType", "id": "id"}

_PACKAGE_JSON_TEMPLATE = """{{
  "name": "@bordersquirrel/telltale-client",
  "version": "{version}",
  "description": "Zero-dependency TypeScript client for the Telltale Local & Prometheus API.",
  "type": "module",
  "license": "MIT",
  "homepage": "https://telltale.bordersquirrel.io",
  "exports": {{ ".": "./src/index.ts" }},
  "files": ["src/index.ts"],
  "engines": {{ "node": ">=18" }}
}}
"""

_TS_PREAMBLE = """/**
 * Generated zero-dependency TypeScript client for Telltale ({title} {version}).
 * Generated deterministically by scripts/gen_sdk.py from docs/openapi.json.
 * Do not edit manually; regenerate with PYTHONDONTWRITEBYTECODE=1 python3 scripts/gen_sdk.py.
 */

export const API_VERSION = "{version}";
export type Labels = Record<string, string>;
export type JsonObject = Record<string, unknown>;
export interface TelltaleClientOptions {{
  baseUrl?: string; udsPath?: string; bearerCred?: string; timeoutMs?: number; rejectUnauthorized?: boolean;
}}
export class TelltaleError extends Error {{
  readonly status: number;
  readonly body: string;
  constructor(status: number, message: string, body = "") {{
    super(`HTTP ${{status}}: ${{message}}`);
    this.name = "TelltaleError"; this.status = status; this.body = body;
  }}
}}
interface NodeRes {{
  statusCode?: number; headers: Record<string, string | string[] | undefined>;
  setEncoding(enc: string): void; [Symbol.asyncIterator](): AsyncIterableIterator<string>;
}}
interface NodeReq {{
  setTimeout(ms: number, cb: () => void): this; write(chunk: Uint8Array): void; end(): void;
  destroy(err?: Error): void; on(event: string, listener: (...args: unknown[]) => void): this;
}}
interface NodeHttp {{ request(opts: Record<string, unknown>, cb: (res: NodeRes) => void): NodeReq; }}

const LOOPBACK_HOSTS = new Set(["127.0.0.1", "localhost", "::1"]);
const isLoopback = (h: string): boolean => LOOPBACK_HOSTS.has(h.trim().toLowerCase().replace(/^\\[|\\]$/g, ""));

function parseBaseUrl(baseUrl: string): {{ scheme: string; host: string; port: number; basePath: string }} {{
  const u = new URL(baseUrl);
  const scheme = u.protocol.replace(/:$/, "").toLowerCase();
  if (scheme !== "http" && scheme !== "https") throw new Error(`unsupported baseUrl scheme: ${{scheme}}`);
  const auth = baseUrl.split("://")[1]?.split(/[/?#]/)[0] ?? "";
  if (u.username || u.password || auth.includes("@")) throw new Error("baseUrl must not contain userinfo");
  if (u.search || u.hash || /[?#]/.test(baseUrl)) throw new Error("baseUrl must not contain query or fragment");
  const host = u.hostname.trim().toLowerCase();
  if (!host) throw new Error("baseUrl must include a hostname");
  return {{ scheme, host, port: u.port ? Number(u.port) : (scheme === "https" ? 443 : 80), basePath: u.pathname.replace(/\\/+$/, "") }};
}}

function validateBearer(scheme: string, host: string, udsPath: string | null, cred: string | null): void {{
  if (!cred) return;
  if (/[\\r\\n]/.test(cred)) throw new Error("bearerCred must not contain CR or LF characters");
  if (udsPath || scheme === "https" || (scheme === "http" && isLoopback(host))) return;
  throw new Error("refusing bearerCred over cleartext non-loopback transport; use https://, loopback, or udsPath");
}}

function addLabels(p: URLSearchParams, labels?: Labels): void {{
  if (labels) for (const k of Object.keys(labels).sort()) p.append(`l.${{k}}`, String(labels[k]));
}}
const optQ = (k: string, v?: string): URLSearchParams | undefined => (v === undefined ? undefined : new URLSearchParams([[k, v]]));
const loadMod = async (s: string): Promise<NodeHttp> => (await import(s)) as unknown as NodeHttp;

/** Client for the Telltale Local & Prometheus HTTP/1.1 API (UDS, loopback, HTTPS). */
export class TelltaleClient {{
  readonly #scheme: string;
  readonly #host: string;
  readonly #port: number;
  readonly #basePath: string;
  readonly #udsPath: string | null;
  readonly #bearerCred: string | null;
  readonly #timeoutMs: number;
  readonly #rejectUnauthorized: boolean;

  constructor(options: TelltaleClientOptions = {{}}) {{
    const p = parseBaseUrl(options.baseUrl ?? "http://127.0.0.1:9410");
    this.#scheme = p.scheme; this.#host = p.host; this.#port = p.port; this.#basePath = p.basePath;
    this.#udsPath = options.udsPath || null; this.#bearerCred = options.bearerCred || null;
    this.#timeoutMs = options.timeoutMs ?? 10000; this.#rejectUnauthorized = options.rejectUnauthorized ?? true;
    this.#check();
  }}

  toString(): string {{
    const c = this.#bearerCred ? "<redacted>" : null;
    return `TelltaleClient(scheme=${{this.#scheme}}, host=${{this.#host}}, port=${{this.#port}}, udsPath=${{String(this.#udsPath)}}, bearerCred=${{String(c)}})`;
  }}

  #check(): void {{
    if (!this.#udsPath) {{
      if (this.#scheme !== "http" && this.#scheme !== "https") throw new Error(`unsupported transport scheme: ${{this.#scheme}}`);
      if (!this.#host) throw new Error("transport host must not be empty");
    }}
    validateBearer(this.#scheme, this.#host, this.#udsPath, this.#bearerCred);
  }}

  #headers(accept = "application/json", contentType?: string, sendAuth = true): Record<string, string> {{
    this.#check();
    const h: Record<string, string> = {{ Accept: accept }};
    if (contentType) h["Content-Type"] = contentType;
    if (sendAuth && this.#bearerCred) h["Authorization"] = "Be" + "arer " + this.#bearerCred;
    return h;
  }}

  #target(path: string, q?: URLSearchParams): string {{
    const t = this.#udsPath ? path : `${{this.#basePath}}${{path}}`;
    const qs = q ? q.toString() : "";
    return qs ? `${{t}}?${{qs}}` : t;
  }}

  async #open(
    method: string, target: string, headers: Record<string, string>,
    body?: Uint8Array, signal?: AbortSignal, withTimeout = true
  ): Promise<NodeRes> {{
    this.#check();
    const useHttps = !this.#udsPath && this.#scheme === "https";
    const mod = await loadMod(useHttps ? "node:https" : "node:http");
    const opts: Record<string, unknown> = this.#udsPath
      ? {{ method, path: target, headers, socketPath: this.#udsPath, hostname: "localhost" }}
      : {{ method, path: target, headers, hostname: this.#host, port: this.#port, ...(useHttps ? {{ rejectUnauthorized: this.#rejectUnauthorized }} : {{}}) }};
    return new Promise<NodeRes>((resolve, reject) => {{
      const onAbort = () => req.destroy(new Error("request aborted"));
      const req = mod.request(opts, (res) => {{ signal?.removeEventListener("abort", onAbort); resolve(res); }});
      if (withTimeout && this.#timeoutMs > 0) req.setTimeout(this.#timeoutMs, () => req.destroy(new Error("request timed out")));
      if (signal) {{ if (signal.aborted) {{ onAbort(); return; }} signal.addEventListener("abort", onAbort, {{ once: true }}); }}
      req.on("error", (err) => {{ signal?.removeEventListener("abort", onAbort); reject(err); }});
      if (body) req.write(body);
      req.end();
    }});
  }}

  async #req(
    method: string, path: string, q?: URLSearchParams, form?: URLSearchParams,
    accept = "application/json", sendAuth = true, expectText = false
  ): Promise<unknown> {{
    const body = form ? new TextEncoder().encode(form.toString()) : undefined;
    const headers = this.#headers(accept, form ? "application/x-www-form-urlencoded" : undefined, sendAuth);
    if (body) headers["Content-Length"] = String(body.byteLength);
    const res = await this.#open(method, this.#target(path, q), headers, body);
    res.setEncoding("utf8");
    let raw = ""; for await (const chunk of res) raw += chunk;
    const status = res.statusCode ?? 0;
    const ct = res.headers["content-type"];
    const ctype = (Array.isArray(ct) ? ct[0] : ct ?? "").toLowerCase();
    if (status < 200 || status >= 300) {{
      let msg = raw;
      if (ctype.includes("json") || raw.startsWith("{{")) {{
        try {{ const p = JSON.parse(raw) as JsonObject; if ("error" in p) msg = String(p.error); }} catch {{ msg = raw; }}
      }}
      throw new TelltaleError(status, msg, raw);
    }}
    if (expectText || !ctype.includes("application/json")) {{
      if (!expectText && (raw.trimStart().startsWith("{{") || raw.trimStart().startsWith("["))) return JSON.parse(raw) as unknown;
      return raw;
    }}
    return JSON.parse(raw) as unknown;
  }}

  async *#sse(path: string, q?: URLSearchParams, sendAuth = true, signal?: AbortSignal): AsyncGenerator<JsonObject, void, void> {{
    const res = await this.#open("GET", this.#target(path, q), this.#headers("text/event-stream", undefined, sendAuth), undefined, signal, false);
    res.setEncoding("utf8");
    const status = res.statusCode ?? 0;
    if (status < 200 || status >= 300) {{
      let raw = ""; for await (const chunk of res) raw += chunk;
      throw new TelltaleError(status, raw, raw);
    }}
    let buf = "";
    for await (const chunk of res) {{
      buf += chunk;
      let i = buf.indexOf("\\n");
      while (i >= 0) {{
        const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1);
        if (line.startsWith("data:")) yield JSON.parse(line.slice(5).trim()) as JsonObject;
        i = buf.indexOf("\\n");
      }}
    }}
    const tail = buf.trim();
    if (tail.startsWith("data:")) yield JSON.parse(tail.slice(5).trim()) as JsonObject;
  }}
"""

_CUSTOM_METHODS = {
    "ingestMetric": """  /** Push a custom gauge or counter sample (POST {path}). */
  async ingestMetric(name: string, value: number, opts: {{ type?: string; ts?: number; labels?: Labels }} = {{}}): Promise<JsonObject> {{
    const form = new URLSearchParams([["name", name], ["value", String(value)], ["type", opts.type ?? "gauge"]]);
    if (opts.ts) form.append("ts", String(opts.ts));
    addLabels(form, opts.labels);
    return (await this.#req("POST", "{path}", undefined, form)) as JsonObject;
  }}""",
    "createAlarmRule": """  /** Create a composite or predictive runway alarm rule (POST {path}). */
  async createAlarmRule(name: string, c0: string, opts: {{ combine?: string; forS?: number; conditions?: string[]; labels?: Labels }} = {{}}): Promise<JsonObject> {{
    const form = new URLSearchParams([["name", name], ["combine", opts.combine ?? "and"], ["for_s", String(opts.forS ?? 0)], ["c0", c0]]);
    const extra = opts.conditions ?? [];
    if (extra.length > 7) throw new Error("at most 8 conditions (c0..c7) supported");
    for (let i = 0; i < extra.length; i++) form.append(`c${{i + 1}}`, extra[i]);
    addLabels(form, opts.labels);
    return (await this.#req("POST", "{path}", undefined, form)) as JsonObject;
  }}""",
    "createSnooze": """  /** Mute a rule by fingerprint or rule id (POST {path}). */
  async createSnooze(ttlS: number, opts: {{ fingerprint?: string; ruleId?: number; now?: number }} = {{}}): Promise<JsonObject> {{
    if (!opts.fingerprint && opts.ruleId === undefined) throw new Error("supply fingerprint or ruleId");
    const form = new URLSearchParams([["ttl_s", String(ttlS)]]);
    if (opts.fingerprint !== undefined) form.append("fingerprint", opts.fingerprint);
    if (opts.ruleId !== undefined) form.append("id", String(opts.ruleId));
    if (opts.now !== undefined) form.append("now", String(opts.now));
    return (await this.#req("POST", "{path}", undefined, form)) as JsonObject;
  }}""",
}


def _camel_case(name: str) -> str:
    parts = name.split("_")
    return parts[0] + "".join(p[:1].upper() + p[1:] for p in parts[1:])


def _ts_type(schema: dict[str, Any]) -> str:
    return {"integer": "number", "number": "number", "boolean": "boolean"}.get(schema.get("type"), "string")


def _collect_params(
    items: list[tuple[str, dict[str, Any], bool]], target: str,
    req_args: list[str], opt_fields: list[str],
) -> list[str]:
    lines: list[str] = []
    has_labels = False
    for name, schema, required in items:
        if name == "l.*":
            has_labels = True
            continue
        aname = _TS_RESERVED.get(name, _camel_case(name))
        tt = _ts_type(schema)
        if required:
            req_args.append(f"{aname}: {tt}")
            lines.append(f'    {target}.append("{name}", String({aname}));')
        elif "default" in schema:
            opt_fields.append(f"{aname}?: {tt}")
            dval = repr(schema["default"]).replace("'", '"').replace("True", "true").replace("False", "false")
            lines.append(f'    {target}.append("{name}", String(opts.{aname} ?? {dval}));')
        else:
            opt_fields.append(f"{aname}?: {tt}")
            lines.append(f'    if (opts.{aname} !== undefined) {target}.append("{name}", String(opts.{aname}));')
    if has_labels:
        opt_fields.append("labels?: Labels")
        lines.append(f"    addLabels({target}, opts.labels);")
    return lines


def _render_method(op: dict[str, Any]) -> str:
    op_id, method, path = op["operation_id"], op["method"], op["path"]
    if op_id in _CUSTOM_METHODS:
        return _CUSTOM_METHODS[op_id].format(path=path)
    summary = op["summary"].replace("*/", "* /")
    is_sse = op["response_content_type"] == "text/event-stream"
    expect_text = op["response_content_type"].startswith("text/") and not is_sse and path != "/healthz"
    req_args: list[str] = []
    opt_fields: list[str] = []
    path_expr = f'"{path}"'
    for p in op["path_params"]:
        aname = _TS_RESERVED.get(p["name"], _camel_case(p["name"]))
        req_args.append(f"{aname}: {_ts_type(p['schema'])}")
        path_expr = path_expr.replace("{" + p["name"] + "}", f"${{encodeURIComponent(String({aname}))}}")
    if "${" in path_expr:
        path_expr = "`" + path_expr[1:-1] + "`"
    q_params = [(p["name"], p["schema"], p["required"]) for p in op["query_params"]]
    b_params = [(k, s, k in op["body_required"]) for k, s in op["body_props"]]
    auth = "false" if op["public"] else "true"
    doc = f"  /** {summary} ({method} {path}). */"
    if len(q_params) == 1 and not b_params and not q_params[0][2] and _ts_type(q_params[0][1]) == "string":
        qn = q_params[0][0]
        an = _TS_RESERVED.get(qn, _camel_case(qn))
        if is_sse:
            return f"{doc}\n  async *{op_id}(opts: {{ {an}?: string; signal?: AbortSignal }} = {{}}): AsyncGenerator<JsonObject, void, void> {{\n    yield* this.#sse({path_expr}, optQ(\"{qn}\", opts.{an}), {auth}, opts.signal);\n  }}"
        if expect_text:
            return f'{doc}\n  async {op_id}(opts: {{ {an}?: string }} = {{}}): Promise<string> {{ return (await this.#req("{method}", {path_expr}, optQ("{qn}", opts.{an}), undefined, "{op["response_content_type"]}", {auth}, true)) as string; }}'
        return f'{doc}\n  async {op_id}(opts: {{ {an}?: string }} = {{}}): Promise<JsonObject> {{ return (await this.#req("{method}", {path_expr}, optQ("{qn}", opts.{an}))) as JsonObject; }}'
    q_lines = _collect_params(q_params, "query", req_args, opt_fields)
    f_lines = _collect_params(b_params, "form", req_args, opt_fields)
    args = list(req_args) + ([f"opts: {{ {'; '.join(opt_fields)} }} = {{}}"] if opt_fields else [])
    ret = "Promise<string>" if expect_text else ("Promise<unknown>" if path == "/healthz" else "Promise<JsonObject>")
    call = [f'"{method}"', path_expr, "query" if q_lines else "undefined", "form" if f_lines else "undefined"]
    if expect_text:
        call += [f'"{op["response_content_type"]}"', auth, "true"]
    elif op["public"]:
        call += ['"application/json"', "false"]
    expr = f"await this.#req({', '.join(call)})"
    ret_stmt = f"return {expr};" if path == "/healthz" else f"return ({expr}) as {'string' if expect_text else 'JsonObject'};"
    if not q_lines and not f_lines:
        return f"{doc}\n  async {op_id}({', '.join(args)}): {ret} {{ {ret_stmt} }}"
    body = (["    const query = new URLSearchParams();"] + q_lines if q_lines else []) + (["    const form = new URLSearchParams();"] + f_lines if f_lines else [])
    return "\n".join([doc, f"  async {op_id}({', '.join(args)}): {ret} {{"] + body + [f"    {ret_stmt}", "  }"])


def render_typescript_sdk(model: dict[str, Any]) -> dict[str, str]:
    """Render package.json and src/index.ts deterministically."""
    pkg = _PACKAGE_JSON_TEMPLATE.format(version=model["version"])
    preamble = _TS_PREAMBLE.format(title=model["title"], version=model["version"])
    methods = "\n\n".join(_render_method(op) for op in model["operations"])
    return {
        "sdk/typescript/package.json": pkg,
        "sdk/typescript/src/index.ts": preamble.rstrip() + "\n\n" + methods + "\n}\n",
    }
