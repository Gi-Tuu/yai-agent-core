> English translation of [中文](README.md) · The Chinese version is canonical; if they disagree, the Chinese wins.

# host_p_java_mcp · Java host over MCP

**English** · [简体中文](README.md)

A **zero-third-party-dependency** Java stdio MCP server (`initialize` / `tools/list` / `tools/call`),
started and called by a Python `AgentCore` through the MCP client (`lookup_ticket`).
It mirrors the [Go example](../host_o_go_mcp/README.md): only the host language changes, the integration path does not.

```bash
# Requires JDK 17+ (with javac); run from the repository root
uv run python examples/host_p_java_mcp/run.py
```

Without a JDK (or with one older than 17), the script prints install instructions and exits with code **2**
(it never tries to install a JDK over the network).
Exit codes: `0` success; `2` environment not ready (`java`/`javac` missing, JRE only, JDK too old); `1` compile failure or failed tool call.

## Layout

| File | Purpose |
|---|---|
| `Main.java` | Minimal Java MCP server: newline-delimited JSON-RPC, exposes `lookup_ticket`. The JDK has no JSON API, so the file carries the smallest JSON reader/writer it needs |
| `run.py` | checks the JDK → compiles with `javac` into a temp directory → `McpToolBridge` starts `java` → registers tools → one ScriptedModel call |

## Java-side notes

- **UTF-8 must be explicit**: JDK 17 does not default to UTF-8 (JEP 400 lands in 18), so stdin/stdout are read and
  written as UTF-8 explicitly, and `javac` runs with `-encoding UTF-8` (`Main.java` contains Chinese ticket text);
- **stdout carries protocol messages only**: every message ends with `\n` and is flushed at once; nothing else goes to stdout;
- **EOF on stdin ends the process cleanly** (closing stdin is how the MCP client stops the subprocess);
- **JSON escaping**: quotes, backslashes, newlines, control characters, Chinese and emoji surrogate pairs follow the
  JSON spec, and the request `id` is echoed back as is.

## MCP boundary

- The Java server exposes only the MCP tool surface; tools remain ordinary `ToolSpec(source="mcp")`;
- No new tool-call channel is introduced; routing/permissions/audit stay in Python;
- This is an **example**, not part of the Python CI matrix; `.github/workflows/java-example.yml`
  runs the `javac` compile + `run.py` only when the example changes (optional job).

## Known limits

- Verified by actually running Temurin JDK 17.0.19 on Windows; the no-JDK path is also covered by an offline test,
  and the Python CI does not require a local JDK;
- `run.py` compiles `Main.java` into a temporary directory, so no `.class` file is left in the repo;
- The Java server implements only the minimal method set needed by the example.
