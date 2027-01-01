# Security Policy

**English** · [简体中文](SECURITY.zh-CN.md)

## Supported versions

| Version | Security updates |
| --- | --- |
| 1.0.x | ✅ |
| 0.62.x | ✅ |
| 0.61.x | ✅ |
| 0.60.x | ✅ |
| 0.59.x | ✅ |
| 0.58.x | ✅ |
| 0.57.x | ✅ |
| 0.56.x | ✅ |
| 0.55.x | ✅ |
| 0.54.x | ✅ |
| 0.53.x | ✅ |
| 0.52.x | ✅ |
| 0.51.x | ✅ |
| 0.50.x | ✅ |
| 0.49.x | ✅ |
| 0.48.x | ✅ |
| 0.47.x | ✅ |
| 0.46.x | ✅ |
| 0.45.x | ✅ |
| 0.44.x | ✅ |
| 0.43.x | ✅ |
| 0.42.x | ✅ |
| 0.41.x | ✅ |
| 0.40.x | ✅ |
| 0.39.x | ✅ |
| 0.38.x | ✅ |
| 0.37.x | ✅ |
| 0.36.x | ✅ |
| 0.35.x | ✅ |
| 0.34.x | ✅ |
| 0.33.x | ✅ |
| 0.32.x | ✅ |
| 0.31.x | ✅ |
| 0.30.x | ✅ |
| 0.29.x | ✅ |
| 0.28.x | ✅ |
| 0.27.x | ✅ |
| 0.26.x | ✅ |
| < 0.26 | ❌ |

> Security fixes ship only in the latest minor (0.27.x); older versions are not backported — the ✅
> above only marks that the version is still inside the support window.

## Secure deployment defaults (read before exposing to the internet)

1. **You must configure API-key authentication.** When `YAI_API_KEY` (or `YAI_API_KEYS`) is not set,
   the FastAPI service ships with authentication **disabled** — this is the zero-config experience for
   local/review environments. On a public deployment without it, anyone can call your endpoint and spend
   your model quota. Set `YAI_API_KEY=<a long random string>` through a secure channel and send
   `Authorization: Bearer <key>` on requests.
2. **Code-tool sandbox boundaries**:
   - `SubprocessSandbox` is demo-grade isolation (restricted builtins, CPU/memory and timeout limits).
     It does **not** isolate the network and does **not** claim to stop a determined escape; it is only
     suitable for pure-computation code.
   - When exposing to the internet or handling untrusted input, use `DockerSandbox` (no network,
     read-only root filesystem, drops ALL capabilities, memory/PID limits), or implement the same
     `ToolSandbox` contract with gVisor / Firecracker.
3. **Discovery is not authorization.** Tools registered via dynamic discovery (MCP / OpenAPI) still
   execute through the unified authorization checks, including `PermissionPolicy`. The default Core
   policy allows calls; hosts must explicitly configure `policy` or declare `approval.required` to
   require approval for risky operations (writes / network / shell). Required approval cannot bypass
   a policy denial, and discovery never bypasses authorization.
4. **Secrets and data.** `.env` is in `.gitignore` — never commit real API keys. All SQLite access uses
   parameterized queries; SQL is never string-concatenated.
5. **Optional execution adapters ship with secure presets.** `BrowserProvider` / `DesktopProvider`
   default to a permissive development policy and emit a warning when used without one; both also
   warn when a policy is passed explicitly but leaves the boundary undeclared — for Browser an empty
   or `*` origin allowlist (`BrowserPolicy.origins_unrestricted`), for Desktop the absence of any
   process identity (exact PID, image name, or full path). Window-title allowlists and control-name
   keywords are filters, not security boundaries. Production must construct
   `BrowserPolicy.secure(...)` / `DesktopPolicy.secure(...)`.

## Reporting a vulnerability

If you discover a security issue, please **do not** open a public issue. Report it privately via:

- GitHub: repository → Security → Report a vulnerability;
- Email: 19252270588@163.com (please include reproduction steps, impact, and a suggested fix).

After confirmation we will reply as soon as possible and keep details private until a fix is released.
