// Minimal stdio MCP server in Java (no third-party dependencies, JDK 17+).
//
// It supports just enough for the YAI MCP Client example:
// initialize, tools/list, tools/call (lookup_ticket), ping.
//
// The JDK ships no JSON API, so this file carries the smallest JSON reader and
// writer it needs. Wire format: newline-delimited JSON-RPC 2.0 over stdin/stdout,
// UTF-8 on both sides (JDK 17 does not default to UTF-8 yet, so the charsets are
// set explicitly here). stdout carries protocol messages only. EOF on stdin ends
// the process cleanly with exit code 0.
//
// Build & run (from the repository root; compile into a scratch directory so no
// .class file lands in the repo). -encoding matters: this file is UTF-8 and the
// sample data below contains non-ASCII text:
//   javac -encoding UTF-8 -d <out-dir> examples/host_p_java_mcp/Main.java
//   java -classpath <out-dir> Main

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class Main {

    private static final String PROTOCOL_VERSION = "2025-06-18";
    private static final String TOOL_NAME = "lookup_ticket";

    private Main() {}

    public static void main(String[] args) throws IOException {
        BufferedReader in =
                new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        // Explicit '\n' framing (never the platform line separator) and a flush after every
        // message, so the client never waits on a half-written reply.
        try (BufferedWriter out =
                new BufferedWriter(new OutputStreamWriter(System.out, StandardCharsets.UTF_8))) {
            String line;
            while ((line = in.readLine()) != null) {
                String trimmed = line.strip();
                if (!trimmed.isEmpty()) {
                    handle(trimmed, out);
                }
            }
        }
    }

    /** Handles one non-empty input line. Malformed JSON is ignored, as in the Go sample. */
    private static void handle(String line, BufferedWriter out) throws IOException {
        Object parsed;
        try {
            parsed = Json.parse(line);
        } catch (Json.JsonException e) {
            return;
        }
        if (!(parsed instanceof Map<?, ?> request)) {
            return;
        }
        Object method = request.get("method");
        if (method != null && !(method instanceof String)) {
            return;
        }
        String name = method == null ? "" : (String) method;
        boolean hasId = request.containsKey("id");
        Object id = request.get("id");
        try {
            dispatch(name, request, hasId, id, out);
        } catch (RuntimeException e) {
            // A bug on our side must not kill the server; the caller still gets a JSON-RPC error.
            fail(hasId, id, -32603, "internal error", out);
        }
    }

    // Same method set and error codes as the Go sample: only notifications/initialized is
    // silent; a reply to a request without an id simply omits the id member.
    private static void dispatch(
            String method, Map<?, ?> request, boolean hasId, Object id, BufferedWriter out)
            throws IOException {
        switch (method) {
            case "initialize" -> reply(hasId, id, obj(
                    "protocolVersion", PROTOCOL_VERSION,
                    "capabilities", obj("tools", obj()),
                    "serverInfo", obj("name", "java-ticket-demo", "version", "0.1.0")), out);
            case "notifications/initialized" -> {
                // notification: no response
            }
            case "ping" -> reply(hasId, id, obj(), out);
            case "tools/list" -> reply(hasId, id, obj("tools", arr(obj(
                    "name", TOOL_NAME,
                    "description", "Look up a demo support ticket by id (offline).",
                    "inputSchema", obj(
                            "type", "object",
                            "properties", obj("ticket_id", obj("type", "string")),
                            "required", arr("ticket_id"))))), out);
            case "tools/call" -> callTool(request, hasId, id, out);
            default -> fail(hasId, id, -32601, "method not found", out);
        }
    }

    private static void callTool(Map<?, ?> request, boolean hasId, Object id, BufferedWriter out)
            throws IOException {
        Object params = request.get("params");
        // Same shape rules as the Go struct decode: params missing, or name / arguments of the
        // wrong type, is "invalid params" (-32602); an unknown tool name is -32601.
        if (!request.containsKey("params") || (params != null && !(params instanceof Map<?, ?>))) {
            fail(hasId, id, -32602, "invalid params", out);
            return;
        }
        Map<?, ?> p = params == null ? Map.of() : (Map<?, ?>) params;
        Object rawName = p.get("name");
        Object rawArguments = p.get("arguments");
        if ((rawName != null && !(rawName instanceof String))
                || (rawArguments != null && !(rawArguments instanceof Map<?, ?>))) {
            fail(hasId, id, -32602, "invalid params", out);
            return;
        }
        if (!TOOL_NAME.equals(rawName)) {
            fail(hasId, id, -32601, "unknown tool", out);
            return;
        }
        String ticketId = "";
        if (rawArguments instanceof Map<?, ?> arguments
                && arguments.get("ticket_id") instanceof String value) {
            ticketId = value;
        }
        reply(hasId, id, obj(
                "content", arr(obj("type", "text", "text", lookupTicket(ticketId))),
                "isError", false), out);
    }

    private static String lookupTicket(String ticketId) {
        switch (ticketId) {
            case "TK-2001":
                return "TK-2001 · open · P1 · 「登录后页面空白」· 3 条回复";
            case "TK-2002":
                return "TK-2002 · closed · P3 · 「导出 CSV 乱码」· 已修复";
            default:
                return "ticket " + ticketId + " not found";
        }
    }

    // ------------------------------------------------------------------ JSON-RPC envelope

    private static void reply(boolean hasId, Object id, Object result, BufferedWriter out)
            throws IOException {
        Map<String, Object> payload = obj("jsonrpc", "2.0", "result", result);
        if (hasId) {
            payload.put("id", id);
        }
        send(payload, out);
    }

    private static void fail(boolean hasId, Object id, int code, String message, BufferedWriter out)
            throws IOException {
        Map<String, Object> payload = obj("jsonrpc", "2.0", "error", obj("code", code, "message", message));
        if (hasId) {
            payload.put("id", id);
        }
        send(payload, out);
    }

    private static void send(Map<String, Object> payload, BufferedWriter out) throws IOException {
        out.write(Json.write(payload));
        out.write('\n');
        out.flush();
    }

    private static Map<String, Object> obj(Object... keyThenValue) {
        Map<String, Object> map = new LinkedHashMap<>();
        for (int i = 0; i < keyThenValue.length; i += 2) {
            map.put((String) keyThenValue[i], keyThenValue[i + 1]);
        }
        return map;
    }

    private static List<Object> arr(Object... items) {
        return new ArrayList<>(Arrays.asList(items));
    }

    // ------------------------------------------------------------------ minimal JSON

    /**
     * Minimal JSON reader/writer: only what the message loop needs.
     *
     * <p>Reading: objects become {@link LinkedHashMap}, arrays {@link ArrayList}, strings
     * {@link String}, literals Boolean / null, numbers {@link Num} (kept as their source text, so
     * an echoed request id comes back byte-for-byte).
     *
     * <p>Writing: the same types plus plain Java numbers. Strings escape quotes, backslashes,
     * control characters, the two JavaScript line separators and lone surrogates; everything
     * else, Chinese included, is written as is and encoded as UTF-8 by the stream.
     */
    private static final class Json {
        private Json() {}

        /** Nesting cap: hostile input must not overflow the stack. */
        private static final int MAX_DEPTH = 512;

        static final class JsonException extends RuntimeException {
            @java.io.Serial
            private static final long serialVersionUID = 1L;

            JsonException(String message) {
                super(message);
            }
        }

        static final class Num {
            private final String raw;

            Num(String raw) {
                this.raw = raw;
            }

            @Override
            public String toString() {
                return raw;
            }
        }

        static Object parse(String text) {
            Cursor cursor = new Cursor(text);
            cursor.ws();
            Object value = cursor.value(0);
            cursor.ws();
            if (cursor.pos != text.length()) {
                throw cursor.error("trailing characters");
            }
            return value;
        }

        private static final class Cursor {
            private final String text;
            private int pos;

            Cursor(String text) {
                this.text = text;
            }

            JsonException error(String what) {
                return new JsonException(what + " at offset " + pos);
            }

            void ws() {
                while (pos < text.length()) {
                    char c = text.charAt(pos);
                    if (c != ' ' && c != '\t' && c != '\n' && c != '\r') {
                        return;
                    }
                    pos++;
                }
            }

            char peek() {
                if (pos >= text.length()) {
                    throw error("unexpected end of input");
                }
                return text.charAt(pos);
            }

            void literal(String word) {
                if (!text.startsWith(word, pos)) {
                    throw error("invalid literal");
                }
                pos += word.length();
            }

            Object value(int depth) {
                if (depth > MAX_DEPTH) {
                    throw error("nesting too deep");
                }
                char c = peek();
                switch (c) {
                    case '{': return object(depth);
                    case '[': return array(depth);
                    case '"': return string();
                    case 't': literal("true"); return Boolean.TRUE;
                    case 'f': literal("false"); return Boolean.FALSE;
                    case 'n': literal("null"); return null;
                    default:
                        if (c == '-' || isDigit(c)) {
                            return number();
                        }
                        throw error("unexpected character");
                }
            }

            Map<String, Object> object(int depth) {
                pos++; // '{'
                Map<String, Object> map = new LinkedHashMap<>();
                ws();
                if (peek() == '}') {
                    pos++;
                    return map;
                }
                while (true) {
                    ws();
                    if (peek() != '"') {
                        throw error("expected string key");
                    }
                    String key = string();
                    ws();
                    if (peek() != ':') {
                        throw error("expected ':'");
                    }
                    pos++;
                    ws();
                    map.put(key, value(depth + 1));
                    ws();
                    char c = peek();
                    pos++;
                    if (c == '}') {
                        return map;
                    }
                    if (c != ',') {
                        throw error("expected ',' or '}'");
                    }
                }
            }

            List<Object> array(int depth) {
                pos++; // '['
                List<Object> list = new ArrayList<>();
                ws();
                if (peek() == ']') {
                    pos++;
                    return list;
                }
                while (true) {
                    ws();
                    list.add(value(depth + 1));
                    ws();
                    char c = peek();
                    pos++;
                    if (c == ']') {
                        return list;
                    }
                    if (c != ',') {
                        throw error("expected ',' or ']'");
                    }
                }
            }

            String string() {
                pos++; // opening quote
                StringBuilder sb = new StringBuilder();
                while (true) {
                    char c = peek();
                    pos++;
                    if (c == '"') {
                        return sb.toString();
                    }
                    if (c == '\\') {
                        char e = peek();
                        pos++;
                        switch (e) {
                            case '"': sb.append('"'); break;
                            case '\\': sb.append('\\'); break;
                            case '/': sb.append('/'); break;
                            case 'b': sb.append('\b'); break;
                            case 'f': sb.append('\f'); break;
                            case 'n': sb.append('\n'); break;
                            case 'r': sb.append('\r'); break;
                            case 't': sb.append('\t'); break;
                            case 'u': sb.append(unicodeEscape()); break;
                            default: throw error("invalid escape");
                        }
                    } else if (c < 0x20) {
                        throw error("unescaped control character in string");
                    } else {
                        sb.append(c);
                    }
                }
            }

            char unicodeEscape() {
                if (pos + 4 > text.length()) {
                    throw error("truncated \\u escape");
                }
                int code = 0;
                for (int i = 0; i < 4; i++) {
                    int digit = Character.digit(text.charAt(pos + i), 16);
                    if (digit < 0) {
                        throw error("invalid \\u escape");
                    }
                    code = (code << 4) | digit;
                }
                pos += 4;
                return (char) code;
            }

            /** Strict JSON number grammar; the lexeme is kept verbatim. */
            Num number() {
                int start = pos;
                if (peek() == '-') {
                    pos++;
                }
                char first = peek();
                if (first == '0') {
                    pos++;
                } else if (isDigit(first)) {
                    while (pos < text.length() && isDigit(text.charAt(pos))) {
                        pos++;
                    }
                } else {
                    throw error("invalid number");
                }
                if (pos < text.length() && text.charAt(pos) == '.') {
                    pos++;
                    if (pos >= text.length() || !isDigit(text.charAt(pos))) {
                        throw error("invalid number");
                    }
                    while (pos < text.length() && isDigit(text.charAt(pos))) {
                        pos++;
                    }
                }
                if (pos < text.length() && (text.charAt(pos) == 'e' || text.charAt(pos) == 'E')) {
                    pos++;
                    if (pos < text.length() && (text.charAt(pos) == '+' || text.charAt(pos) == '-')) {
                        pos++;
                    }
                    if (pos >= text.length() || !isDigit(text.charAt(pos))) {
                        throw error("invalid number");
                    }
                    while (pos < text.length() && isDigit(text.charAt(pos))) {
                        pos++;
                    }
                }
                return new Num(text.substring(start, pos));
            }

            private static boolean isDigit(char c) {
                return c >= '0' && c <= '9';
            }
        }

        static String write(Object value) {
            StringBuilder sb = new StringBuilder();
            writeTo(value, sb);
            return sb.toString();
        }

        private static void writeTo(Object value, StringBuilder sb) {
            if (value == null) {
                sb.append("null");
            } else if (value instanceof String s) {
                writeString(s, sb);
            } else if (value instanceof Boolean b) {
                sb.append(b.booleanValue());
            } else if (value instanceof Num n) {
                sb.append(n.raw);
            } else if (value instanceof Number n) {
                writeNumber(n, sb);
            } else if (value instanceof Map<?, ?> map) {
                sb.append('{');
                boolean first = true;
                for (Map.Entry<?, ?> entry : map.entrySet()) {
                    if (!first) {
                        sb.append(',');
                    }
                    first = false;
                    if (!(entry.getKey() instanceof String key)) {
                        throw new IllegalArgumentException("JSON object keys must be strings");
                    }
                    writeString(key, sb);
                    sb.append(':');
                    writeTo(entry.getValue(), sb);
                }
                sb.append('}');
            } else if (value instanceof List<?> list) {
                sb.append('[');
                boolean first = true;
                for (Object item : list) {
                    if (!first) {
                        sb.append(',');
                    }
                    first = false;
                    writeTo(item, sb);
                }
                sb.append(']');
            } else {
                throw new IllegalArgumentException("cannot write " + value.getClass().getName() + " as JSON");
            }
        }

        private static void writeNumber(Number n, StringBuilder sb) {
            // Double.toString() would emit NaN / Infinity, which are not JSON.
            if ((n instanceof Double d && !Double.isFinite(d))
                    || (n instanceof Float f && !Float.isFinite(f))) {
                throw new IllegalArgumentException("NaN / Infinity are not JSON numbers");
            }
            sb.append(n.toString());
        }

        private static void writeString(String s, StringBuilder sb) {
            sb.append('"');
            for (int i = 0; i < s.length(); i++) {
                char c = s.charAt(i);
                switch (c) {
                    case '"' -> sb.append("\\\"");
                    case '\\' -> sb.append("\\\\");
                    case '\n' -> sb.append("\\n");
                    case '\r' -> sb.append("\\r");
                    case '\t' -> sb.append("\\t");
                    case '\b' -> sb.append("\\b");
                    case '\f' -> sb.append("\\f");
                    default -> {
                        boolean surrogatePair = Character.isHighSurrogate(c)
                                && i + 1 < s.length()
                                && Character.isLowSurrogate(s.charAt(i + 1));
                        if (surrogatePair) {
                            sb.append(c).append(s.charAt(i + 1)); // encoded as UTF-8 by the stream
                            i++;
                        } else if (c < 0x20 || c == '\u2028' || c == '\u2029' || Character.isSurrogate(c)) {
                            // control characters, JS line separators, lone surrogates
                            sb.append("\\u").append(String.format("%04x", (int) c));
                        } else {
                            sb.append(c);
                        }
                    }
                }
            }
            sb.append('"');
        }
    }
}
