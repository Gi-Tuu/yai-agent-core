"""注册 / 卸载 Chrome、Edge 的 Native Messaging Host（Windows，用户级 HKCU）。

这是"把扩展接到本地 Bridge"的一次性机器配置，**不修改仓库、不需要管理员权限**：
1. 校验扩展 ID（32 位 a–p）与启动器可执行文件；
2. 生成 Bridge 配置（allowed_origins + initialize + sidecar_command，无模型凭据）；
3. 生成 native host manifest（path 指向启动器）；
4. 写 HKCU 注册表（Chrome / Edge 可分别指定）。

用法::

    # 注册（Chrome + Edge；--python 指向装了 yai-agent-core 的解释器）
    python scripts/register_native_host.py --extension-id <32位ID> \
        --launcher "dist\\yai-bridge.exe" --python ".venv\\Scripts\\python.exe"

    # 只看会写什么，不落盘
    python scripts/register_native_host.py --extension-id <id> --launcher ... --dry-run

    # 卸载
    python scripts/register_native_host.py --unregister

安全说明：不写密钥；模型凭据由 Chrome 拉起的进程通过环境变量继承（推荐用户级
`setx OPENAI_API_KEY ...` 后重启 Chrome），不要把 Key 放进扩展或 manifest。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

HOST_NAME = "com.yai.agentcore"
#: Playwright MCP 固定版本（供应链：不用 @latest，避免每次拉起都拿新代码）。
PLAYWRIGHT_MCP_VERSION = "0.0.84"
_EXTENSION_ID_RE = re.compile(r"^[a-p]{32}$")
_REGISTRY_ROOTS = {
    "chrome": r"Software\Google\Chrome\NativeMessagingHosts",
    "edge": r"Software\Microsoft\Edge\NativeMessagingHosts",
}
_DEFAULT_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "YAI"


def _fail(message: str) -> int:
    print(f"[register-native-host] {message}", file=sys.stderr)
    return 2


def _masked_preview(payload: dict[str, Any]) -> dict[str, Any]:
    """dry-run 预览副本：``api_key`` 只留 ``***末4位``，绝不打印明文 Key。"""
    preview = json.loads(json.dumps(payload, ensure_ascii=False))
    initialize = preview.get("initialize")
    model = initialize.get("model") if isinstance(initialize, dict) else None
    if isinstance(model, dict) and model.get("api_key"):
        key = str(model["api_key"])
        model["api_key"] = ("***" + key[-4:]) if key else ""
    return preview


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    """与 Bridge 共用原子写（同目录 temp+fsync+os.replace，旧版轮为 ``.bak``）。"""
    try:
        from yai_core.sidecar.native_bridge import atomic_write_json as _atomic
    except Exception:  # noqa: BLE001 - 独立运行时（无 yai_core）退化实现
        _atomic = None  # type: ignore[assignment]
    if _atomic is not None:
        _atomic(path, payload)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        path.with_name(path.name + ".bak").write_bytes(path.read_bytes())
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _write_json(path: Path, payload: dict[str, Any], *, dry_run: bool) -> None:
    if dry_run:
        # 预览必须脱敏：注册脚本可能在 CI / 截图里被看到。
        preview = _masked_preview(payload)
        print(
            f"[dry-run] would write {path}:\n"
            f"{json.dumps(preview, ensure_ascii=False, indent=2)}"
        )
        return
    _atomic_write_json(path, payload)


def _register_windows(key_path: str, manifest_path: Path, *, dry_run: bool) -> bool:
    if dry_run:
        print(f"[dry-run] would set HKCU\\{key_path} default = {manifest_path}")
        return True
    try:
        import winreg
    except ImportError:  # pragma: no cover - 非 Windows
        return False
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_WRITE) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(manifest_path))
    return True


def _unregister_windows(*, dry_run: bool) -> list[str]:
    removed: list[str] = []
    try:
        import winreg
    except ImportError:  # pragma: no cover - 非 Windows
        return removed
    for browser, root in _REGISTRY_ROOTS.items():
        key_path = f"{root}\\{HOST_NAME}"
        if dry_run:
            print(f"[dry-run] would delete HKCU\\{key_path}")
            removed.append(browser)
            continue
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key_path)
            removed.append(browser)
        except FileNotFoundError:
            continue
    return removed


def _load_env_file(path: str) -> dict[str, str]:
    """读 ``.env`` 的 KEY=VALUE（不打印值）；用于把模型配置写进本地 bridge.json。"""
    values: dict[str, str] = {}
    for line in Path(path).expanduser().read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if not text or text.startswith("#") or "=" not in text:
            continue
        key, _, value = text.partition("=")
        value = value.strip().strip("\"'")
        if key.strip():
            values[key.strip()] = value
    return values


def _model_config(values: dict[str, str]) -> dict[str, Any]:
    model: dict[str, Any] = {"provider": "openai-compatible"}
    mapping = {
        "OPENAI_API_KEY": "api_key",
        "OPENAI_BASE_URL": "base_url",
        "LLM_MODEL": "model",
        "LLM_STRONG_MODEL": "strong_model",
    }
    for env_key, config_key in mapping.items():
        if values.get(env_key):
            model[config_key] = values[env_key]
    return model if "api_key" in model else {}


def _browser_mcp(
    server: str, *, headless: bool, cdp_endpoint: str = ""
) -> list[dict[str, Any]]:
    if server == "none":
        return []
    if server != "playwright":
        raise ValueError(f"未知 MCP 浏览器服务器：{server}")
    if cdp_endpoint:
        # 连接一个已经在跑的 Chrome（用户当前会话），工具操作的是这个浏览器。
        args = [
            "-y",
            f"@playwright/mcp@{PLAYWRIGHT_MCP_VERSION}",
            "--cdp-endpoint",
            cdp_endpoint,
        ]
    else:
        args = ["-y", f"@playwright/mcp@{PLAYWRIGHT_MCP_VERSION}", "--browser", "chrome"]
        if headless:
            args.append("--headless")
    if cdp_endpoint:
        # 由 launcher 负责“端点不通时自动拉起 Chrome；仍失败则回退 MCP 自管浏览器”，
        # 避免 sidecar 初始化直接 ECONNREFUSED 导致所有 browser_* 不可用。
        launcher = Path(__file__).resolve().parent / "playwright_mcp_launcher.py"
        return [
            {
                "alias": "browser",
                "command": sys.executable,
                "args": [str(launcher), *args],
                "prefix": "browser_",
            }
        ]
    return [
        {
            "alias": "browser",
            "command": "npx",
            "args": args,
            "prefix": "browser_",
        }
    ]


def register(args: argparse.Namespace) -> int:
    if not _EXTENSION_ID_RE.fullmatch(args.extension_id or ""):
        return _fail("--extension-id 必须是 32 位 a–p 的 Chrome 扩展 ID")
    launcher = Path(args.launcher).expanduser().resolve()
    if not launcher.is_file():
        return _fail(f"启动器不存在：{launcher}")
    python = Path(args.python).expanduser().resolve()
    if not python.is_file():
        return _fail(f"--python 不存在：{python}")

    config_path = Path(args.config).expanduser().resolve()
    manifest_path = Path(args.manifest).expanduser().resolve()
    origin = f"chrome-extension://{args.extension_id}/"

    initialize: dict[str, Any] = {
        "policy": {"mode": args.policy_mode},
        "interaction_timeout": 300,
    }
    if args.env_file:
        model = _model_config(_load_env_file(args.env_file))
        if model:
            initialize["model"] = model
        else:
            print("[register-native-host] .env 里没找到 OPENAI_API_KEY，跳过模型配置")
    try:
        mcp = _browser_mcp(
            args.browser_mcp, headless=args.mcp_headless, cdp_endpoint=args.cdp_endpoint
        )
    except ValueError as exc:
        return _fail(str(exc))
    if mcp:
        initialize["mcp"] = mcp

    config: dict[str, Any] = {
        "allowed_origins": [origin],
        "initialize": initialize,
        "max_task_chars": 4000,
        "sidecar_command": [str(python), "-m", "yai_core.sidecar"],
    }
    manifest = {
        "name": HOST_NAME,
        "description": "YAI Agent Core Native Messaging Bridge",
        "path": str(launcher),
        "type": "stdio",
        "allowed_origins": [origin],
    }
    _write_json(config_path, config, dry_run=args.dry_run)
    _write_json(manifest_path, manifest, dry_run=args.dry_run)

    registered: list[str] = []
    browsers = [item.strip() for item in args.browsers.split(",") if item.strip()]
    for browser in browsers:
        root = _REGISTRY_ROOTS.get(browser)
        if root is None:
            return _fail(f"未知浏览器：{browser}（只支持 chrome / edge）")
        if _register_windows(f"{root}\\{HOST_NAME}", manifest_path, dry_run=args.dry_run):
            registered.append(browser)

    result = {
        "ok": bool(registered) or args.dry_run,
        "host": HOST_NAME,
        "extension_id": args.extension_id,
        "origin": origin,
        "launcher": str(launcher),
        "config": str(config_path),
        "manifest": str(manifest_path),
        "registered": registered,
        "dry_run": args.dry_run,
        "policy_mode": args.policy_mode,
        "model_configured": bool(initialize.get("model", {}).get("api_key")),
        "model_base_url": initialize.get("model", {}).get("base_url", ""),
        "model_name": initialize.get("model", {}).get("model", ""),
        "mcp_servers": [item.get("alias") for item in initialize.get("mcp", [])],
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


def unregister(args: argparse.Namespace) -> int:
    removed = _unregister_windows(dry_run=args.dry_run)
    manifest_path = Path(args.manifest).expanduser().resolve()
    config_path = Path(args.config).expanduser().resolve()
    if not args.dry_run:
        for path in (manifest_path,):
            if path.exists():
                path.unlink()
    print(
        json.dumps(
            {
                "ok": True,
                "removed_registry": removed,
                "manifest_deleted": str(manifest_path) if not args.dry_run else "(dry-run)",
                "config_kept": str(config_path),
                "dry_run": args.dry_run,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="注册/卸载 YAI Native Messaging Host（Windows）")
    parser.add_argument("--extension-id", default="", help="Chrome/Edge 扩展 ID（32 位 a–p）")
    parser.add_argument("--launcher", default="", help="Bridge 启动器可执行文件路径")
    parser.add_argument("--python", default=sys.executable, help="运行 yai_core.sidecar 的 Python")
    parser.add_argument(
        "--config",
        default=str(_DEFAULT_DIR / "bridge.json"),
        help="Bridge 配置路径（默认 %%LOCALAPPDATA%%\\YAI\\bridge.json）",
    )
    parser.add_argument(
        "--manifest",
        default=str(_DEFAULT_DIR / f"{HOST_NAME}.json"),
        help="native host manifest 路径",
    )
    parser.add_argument("--browsers", default="chrome,edge", help="逗号分隔：chrome,edge")
    parser.add_argument(
        "--env-file",
        default="",
        help="可选：从 .env 读取 OPENAI_API_KEY / OPENAI_BASE_URL / LLM_MODEL 写进本地配置"
        "（只写本地 bridge.json，不打印值）",
    )
    parser.add_argument(
        "--browser-mcp",
        choices=("none", "playwright"),
        default="none",
        help="可选：接入浏览器 MCP 服务器（Playwright MCP，按需可选，不影响内核依赖）",
    )
    parser.add_argument(
        "--mcp-headless",
        action="store_true",
        help="Playwright MCP 以无头模式运行（默认有头，用户能看到被操作的 Chrome）",
    )
    parser.add_argument(
        "--cdp-endpoint",
        default="",
        help="连接已有 Chrome 的 CDP 端点（如 http://127.0.0.1:9222）；给了就控制该浏览器会话",
    )
    parser.add_argument(
        "--policy-mode",
        choices=("auto", "allow_all", "deny_all"),
        default="auto",
        help="Sidecar 权限策略：auto=白名单外询问（默认，面板弹审批）",
    )
    parser.add_argument("--dry-run", action="store_true", help="只打印，不落盘/写注册表")
    parser.add_argument("--unregister", action="store_true", help="删除注册表与 manifest")
    args = parser.parse_args(argv)
    if sys.platform != "win32":
        return _fail("本脚本目前只支持 Windows（其它平台按 Chrome 文档放置 manifest）")
    if args.unregister:
        return unregister(args)
    if not args.extension_id or not args.launcher:
        return _fail("注册需要 --extension-id 与 --launcher")
    return register(args)


if __name__ == "__main__":
    raise SystemExit(main())
