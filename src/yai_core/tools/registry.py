from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from yai_core.types import ToolSpec, validate_egress_paths

# 轻量目录里每条摘要的最大长度：工具数量增长后，目录只保留一句话能力说明。
_CATALOG_SUMMARY_CHARS = 80


def _one_line(description: str, limit: int = _CATALOG_SUMMARY_CHARS) -> str:
    """把工具描述压成一句话摘要：取首行、去空白、超长截断。"""
    first = description.strip().splitlines()[0] if description.strip() else ""
    return first if len(first) <= limit else first[: limit - 1] + "…"


class ToolRegistry:
    """统一工具注册表：Native / OpenAPI / MCP 工具在此同构。"""

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._tools:
            raise ValueError(f"工具 {spec.name!r} 已注册，名称必须唯一")
        validate_egress_paths(spec.name, spec.governance.egress_text, spec.input_schema)
        self._tools[spec.name] = spec

    def register_many(self, specs: Iterable[ToolSpec]) -> None:
        for spec in specs:
            self.register(spec)

    def get(self, name: str) -> ToolSpec:
        if name not in self._tools:
            raise KeyError(f"未知工具 {name!r}，当前可用：{list(self._tools)}")
        return self._tools[name]

    def has(self, name: str) -> bool:
        return name in self._tools

    def schema_signature(self) -> tuple[int, tuple[str, ...]]:
        """轻量可见工具签名：用于检测宿主在会话中途直接增删/重建 registry 后同步 schema。"""
        return (len(self._tools), tuple(sorted(self._tools.keys())))

    def all(self) -> list[ToolSpec]:
        """内部存储视图：保持注册顺序（注册 / 注销 / 执行逻辑用，不做排序）。"""
        return list(self._tools.values())

    def _ordered(self) -> list[ToolSpec]:
        """喂给模型的枚举视图：按 name 确定性排序。

        内部存储仍保持注册顺序（``all()`` 不变）；仅让系统提示目录与
        function-calling schema 的字节序列稳定，避免宿主注册顺序波动无谓
        击穿提示缓存的稳定前缀（工具集真正变化时重建一次缓存是合理的）。
        """
        return sorted(self._tools.values(), key=lambda spec: spec.name)

    def llm_schemas(self) -> list[dict]:
        return [spec.llm_schema() for spec in self._ordered()]

    def catalog(self) -> list[dict[str, str]]:
        """轻量工具目录：只含 name + 一句话摘要。

        工具数量增长后，系统提示/能力检索先看目录，模型选定工具后再用
        ``schemas_for`` 取完整 JSON Schema，避免把上百个工具的参数结构一次性
        塞进上下文（两层工具目录）。
        """
        return [
            {"name": s.name, "summary": _one_line(s.description)}
            for s in self._ordered()
        ]

    def schemas_for(self, names: Iterable[str]) -> list[dict[str, Any]]:
        """按名称返回完整 function-calling schema；未知名称抛 KeyError。"""
        return [self.get(name).llm_schema() for name in names]

    def describe(self) -> str:
        """给系统提示词用的工具清单文本（完整描述）。"""
        if not self._tools:
            return "（当前宿主没有提供任何工具）"
        return "\n".join(f"- {s.name}: {s.description}" for s in self._ordered())

    def catalog_text(self) -> str:
        """给系统提示词用的**轻量**工具目录：name + 一句话摘要。

        两层工具目录的第一层：系统提示只放这一行概览，完整参数结构（JSON
        Schema）在模型需要发起 function-calling 时才经 ``schemas_for`` 注入，
        工具数量增长后系统提示不随参数膨胀。
        """
        items = self.catalog()
        if not items:
            return "（当前宿主没有提供任何工具）"
        return "\n".join(f"- {it['name']}: {it['summary']}" for it in items)

    def unregister(self, name: str) -> bool:
        """移除一个已注册工具；返回是否真的移除了（不存在返回 False）。"""
        if name in self._tools:
            del self._tools[name]
            return True
        return False

    def __len__(self) -> int:
        return len(self._tools)
