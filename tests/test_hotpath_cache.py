"""热路径缓存（estimate_tokens LRU）零语义变化回归测试。"""

from __future__ import annotations

import random

from yai_core.kernel.context import _CJK_RE, estimate_tokens, message_cost_tokens
from yai_core.types import ChatMessage


def _reference_estimate(text: str) -> int:
    if not text:
        return 0
    cjk = len(_CJK_RE.findall(text))
    other = len(text) - cjk
    return cjk + (other + 3) // 4


def test_estimate_tokens_cached_matches_reference() -> None:
    rng = random.Random(7)
    alphabet = (
        list("abcdef0123456789 \n\t{}[]()=+-:;,")
        + list("你好世界数据结构与算法情感陪伴模型工具调用中文测试")
        + ["🙂", "🚀", "α", "β"]
    )
    samples = ["", "a", "中", "hello world"]
    for _ in range(600):
        samples.append("".join(rng.choice(alphabet) for _ in range(rng.randint(0, 400))))
    for text in samples:
        assert estimate_tokens(text) == _reference_estimate(text)


def test_message_cost_tokens_stable_across_repeats() -> None:
    calls = [
        {
            "id": "c1",
            "type": "function",
            "function": {"name": "search", "arguments": '{"q":"年糕"}'},
        }
    ]
    msgs = [
        ChatMessage(role="user", content="请记住我养的猫叫年糕，今年三岁了。"),
        ChatMessage(role="assistant", content="好的，年糕三岁。" * 80, tool_calls=calls),
    ]
    first = [message_cost_tokens(m) for m in msgs]
    for _ in range(10):
        assert [message_cost_tokens(m) for m in msgs] == first


def test_vector_norms_cache_consistency_and_invalidation(tmp_path) -> None:
    """语义召回范数缓存：重复召回结果一致，合并/删除/覆盖后不残留脏范数。"""
    import asyncio
    import math

    from yai_core.memory.vault import MemoryVault

    vectors = {
        "猫 年糕": [0.9, 0.1, 0.0, 0.2],
        "狗 旺财": [0.1, 0.9, 0.2, 0.0],
        "代码 Python": [0.0, 0.2, 0.9, 0.1],
        "q猫": [0.85, 0.12, 0.02, 0.18],
    }

    class _FakeEmbedder:
        async def embed_texts(self, texts):
            out = []
            for t in texts:
                if t in vectors:
                    out.append(list(vectors[t]))
                    continue
                best = next((v for k, v in vectors.items() if k in t or t in k), None)
                if best is not None:
                    out.append(list(best))
                else:
                    out.append([0.25, 0.25, 0.25, 0.25])
            return out

    vault = MemoryVault(storage_path=tmp_path / "mem.json", embedder=_FakeEmbedder())
    vault.remember("猫 年糕", tags=["宠物"])
    vault.remember("狗 旺财", tags=["宠物"])
    vault.remember("代码 Python", tags=["编程"])

    r1 = asyncio.run(vault.arecall("q猫", k=3))
    assert r1
    assert set(vault._vector_norms.keys()).issubset(vault._vectors.keys())
    for nid, norm in vault._vector_norms.items():
        assert math.isclose(norm, math.sqrt(sum(x * x for x in vault._vectors[nid])), rel_tol=1e-12)

    # 第二次召回走缓存分支，结果必须与第一次完全一致
    r2 = asyncio.run(vault.arecall("q猫", k=3))
    assert [(r['id'], r['score']) for r in r2] == [(r['id'], r['score']) for r in r1]

    # 合并重复记忆后旧向量与范数一并失效
    _, merged = vault.remember("猫 年糕", tags=["主子"])
    assert merged
    asyncio.run(vault.arecall("q猫", k=3))
    assert set(vault._vector_norms.keys()).issubset(vault._vectors.keys())

    # 删除后 _vector_norms 同步清理（走公开删除接口）
    target_id = next(iter(vault._vectors))
    if hasattr(vault, "forget"):
        vault.forget(target_id)
    elif hasattr(vault, "delete"):
        vault.delete(target_id)
    else:
        vault._remove(target_id)
    assert target_id not in vault._vectors
    assert target_id not in vault._vector_norms
