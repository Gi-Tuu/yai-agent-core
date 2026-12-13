"""AgentCore 的集中配置对象：默认值、入参校验与可复用配置。

为什么需要它：:class:`~yai_core.core.AgentCore` 的可选参数很多（路由、发现、沙箱、
记忆、压缩、选档、超时、预算……），直接用一长串关键字参数虽然直接，但宿主在多处
实例化 core（多专员 / 多子员工 / 测试 / 部署）时难以复用同一份配置，也缺少统一的
早期校验。:class:`CoreConfig` 把这些**与具体模型实例无关**的选项收敛成一个可命名、
可传递、可校验的数据对象：

- 默认值与 ``AgentCore.__init__`` 的关键字默认值保持一致（不传即等价）；
- :meth:`validate` 在构造早期就拒绝非法取值（迭代次数、预算类型、压缩策略、
  llm_router 取值、超时等），把错误挡在装配阶段而不是运行中途；
- :meth:`AgentCore.from_config` 用一份配置 + 一个模型实例构造 core。

本模块零第三方依赖，且不导入 ``core``（避免循环）；注入对象（channel / policy /
discovery / sandbox 等）只做类型标注，内核不持有它们的具体实现。
"""

from __future__ import annotations

import dataclasses
import inspect
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from yai_core.diagnostics import DiagnosticSink
from yai_core.kernel import (
    DEFAULT_MODEL_TIMEOUT,
    AdaptiveRouter,
    Budget,
    CompactionPolicy,
)
from yai_core.metrics import MetricsRecorder
from yai_core.spi import (
    Channel,
    EmbeddingProvider,
    MemoryStore,
    PermissionPolicy,
    RouteSelector,
    StorageCipher,
    ToolDiscovery,
    ToolSandbox,
)
from yai_core.verification import OutcomeVerifier


def _is_positive_int(value: Any) -> bool:
    """严格正整数：bool 不算（True 虽是 int 子类但语义上不是次数配置）。"""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _is_nonneg_int(value: Any) -> bool:
    """非负整数：bool 不算。"""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


@dataclass
class CoreConfig:
    """与模型实例无关的全部 :class:`AgentCore` 可选项；默认值等价于直接传 kwargs。"""

    # 注入对象（SPI）。
    channel: Channel | None = None
    memory: MemoryStore | None = None
    policy: PermissionPolicy | None = None
    router: AdaptiveRouter | None = None
    discovery: ToolDiscovery | None = None
    sandbox: ToolSandbox | None = None
    learning: RouteSelector | None = None
    on_diagnostic: DiagnosticSink | None = None
    on_feedback: Callable[..., None] | None = None
    # 运行指标收集器（None=内核默认建一个零依赖 MetricsRecorder；可注入共享/自定义实现）。
    metrics: MetricsRecorder | None = None
    # 路由 / 能力开关。
    auto_approve_tools: bool = True
    llm_router: bool | Literal["auto"] = False
    composition: bool = False
    #: direct 策略下模型若仍返回 tool_calls：默认沿用旧行为（执行），
    #: 开启后失败关闭（不执行、发 ERROR、保留文字回答）。
    strict_direct: bool = False
    # 代码工具与长期记忆。
    code_storage: Path | str | None = None
    long_memory: bool = False
    memory_storage: Path | str | None = None
    memory_cipher: StorageCipher | None = None
    # 长期记忆语义召回：memory_embedder 为第八 SPI（None=纯词法召回）；
    # auto_memory_recall 开启后任务起始自动把相关记忆注入上下文（须先开 long_memory）。
    memory_embedder: EmbeddingProvider | None = None
    auto_memory_recall: bool = False
    auto_recall_k: int = 3
    #: 长期记忆落盘加载失败时的处置（v0.26 P0）：quarantine / read_only / raise，
    #: 语义见 yai_core.memory.vault.CORRUPTION_POLICIES。默认隔离备份后继续，
    #: 绝不静默覆盖原始档案。
    memory_corruption_policy: str = "quarantine"
    #: 可选的租户 / 所有者标识（v0.26 P0 记忆隔离最小方案）：写入落盘并校验；
    #: 文件 owner 不一致时拒绝读取并只读降级，防止跨租户读/覆盖。
    memory_owner: str | None = None
    #: 任务结果验收器（v0.26 Outcome Verification）：run 结束时收集收据/工具证据，
    #: 交给它判定目标是否达成；None 表示不做验收（保持旧行为）。
    outcome_verifier: OutcomeVerifier | None = None
    # 循环 / 上下文控制。
    max_iters: int = 6
    max_clarify_rounds: int = 2
    full_schema_budget: int = 24
    context_compaction: bool | CompactionPolicy = False
    # 单轮运行的上下文字符预算（Context.max_chars 同口径，字符仅是 token 的
    # 代理量）：默认 24000（旧行为）；宿主接大窗口模型时可调大（如 160000），
    # 须与 CompactionPolicy.hard_max_chars 对齐传入，否则硬裁剪仍按此值丢旧轮。
    context_max_chars: int = 24000
    # token 预算（>0 启用 token 口径，与字符预算互斥）：估算口径见
    # kernel.context.estimate_tokens；0（默认）= 纯字符口径旧行为。
    context_max_tokens: int = 0
    # 单个工具结果回灌进上下文前的字符上界（None=关闭）；默认值与
    # yai_core.tools.executor.DEFAULT_TOOL_RESULT_CHARS 对齐（16000）。
    tool_result_char_limit: int | None = 16_000
    # 成本 / 韧性。
    cost_aware: bool = True
    model_timeout: float | None = DEFAULT_MODEL_TIMEOUT
    # 普通工具 handler 的墙上超时（None=关闭，默认关闭）。代码工具走沙箱自己的
    # code_timeout，不在这个开关管辖内。
    tool_timeout: float | None = None
    budget: Budget | None = None

    def validate(self) -> CoreConfig:
        """校验全部取值；非法即抛 ValueError（装配早期失败，而非运行中途）。"""
        if not _is_positive_int(self.max_iters):
            raise ValueError("max_iters 必须是 >=1 的整数")
        if not _is_nonneg_int(self.max_clarify_rounds):
            raise ValueError("max_clarify_rounds 必须是 >=0 的整数")
        if not _is_nonneg_int(self.full_schema_budget):
            raise ValueError("full_schema_budget 必须是 >=0 的整数")
        if self.tool_result_char_limit is not None and not _is_positive_int(
            self.tool_result_char_limit
        ):
            raise ValueError("tool_result_char_limit 必须是正整数或 None")
        if self.llm_router not in (True, False, "auto"):
            raise ValueError('llm_router 只接受 True、False 或 "auto"')
        if not isinstance(self.strict_direct, bool):
            raise ValueError("strict_direct 必须是布尔值")
        if not isinstance(self.context_compaction, (bool, CompactionPolicy)):
            raise ValueError("context_compaction 只接受 False、True 或 CompactionPolicy")
        if not _is_positive_int(self.context_max_chars):
            raise ValueError("context_max_chars 必须是 >=1 的整数")
        if not _is_nonneg_int(self.context_max_tokens):
            raise ValueError("context_max_tokens 必须是 >=0 的整数")
        if self.budget is not None and not isinstance(self.budget, Budget):
            raise ValueError("budget 必须是 yai_core.Budget 实例或 None")
        for label, value in (
            ("model_timeout", self.model_timeout),
            ("tool_timeout", self.tool_timeout),
        ):
            if value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
                raise ValueError(f"{label} 必须是正数或 None")
        if self.auto_memory_recall and not self.long_memory:
            raise ValueError("auto_memory_recall=True 时必须同时启用 long_memory=True")
        if self.memory_corruption_policy not in ("quarantine", "read_only", "raise"):
            raise ValueError(
                "memory_corruption_policy 只接受 quarantine、read_only 或 raise"
            )
        if self.memory_owner is not None and not str(self.memory_owner).strip():
            raise ValueError("memory_owner 必须是非空字符串或 None")
        if self.outcome_verifier is not None and not callable(
            getattr(self.outcome_verifier, "verify", None)
        ):
            raise ValueError("outcome_verifier 必须实现 async verify(goal, ...) 方法或为 None")
        if not _is_positive_int(self.auto_recall_k):
            raise ValueError("auto_recall_k 必须是 >=1 的整数")
        if self.memory_embedder is not None and not inspect.iscoroutinefunction(
            getattr(self.memory_embedder, "embed_texts", None)
        ):
            raise ValueError("memory_embedder 必须实现 async embed_texts(texts) 方法")
        if self.metrics is not None:
            for method in ("on_run_start", "record_event", "on_run_finish", "snapshot"):
                if not callable(getattr(self.metrics, method, None)):
                    raise ValueError(
                        "metrics 必须实现 on_run_start/record_event/on_run_finish/snapshot "
                        "方法，或传 None 使用内核默认收集器"
                    )
        return self

    def as_kwargs(self) -> dict[str, Any]:
        """展开为 ``AgentCore(model, **cfg.as_kwargs())`` 所需的关键字参数字典。

        只做**浅拷贝**：注入的 SPI 对象（channel / memory / policy / sandbox /
        discovery / learning / metrics / outcome_verifier 等）必须按引用交给
        ``AgentCore``。``dataclasses.asdict`` 会 deepcopy 它们，导致宿主持有的
        句柄与内核实际使用的对象脱节（收不到事件、历史读不到、运行时撤销权限
        不生效），含锁/连接/线程的实现（如内置 SqliteStore）甚至会直接抛出
        ``TypeError``。配置里的值对象（CountBudget / CompactionPolicy）本身不可变，
        也不需要复制。
        """
        return {
            field.name: getattr(self, field.name)
            for field in dataclasses.fields(self)
        }
