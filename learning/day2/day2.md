# 第 2 课：类与 dataclass

对应练习：`learning/day2/day2.py`

## 本课目标

能定义类、理解 `__init__` 与 `self`、用 `@dataclass` 写数据结构，并知道它和字典的区别。

---

## 1. 创建类：两步

```python
class Note:                          # 第一步：定义蓝图
    def __init__(self, title: str) -> None:
        self.title = title

note = Note("Core 骨架")              # 第二步：按蓝图创建对象
print(note.title)                    # Core 骨架
```

- `class` 只是画图纸，此时没有对象。
- `类名(...)` 才创建对象，并**自动执行** `__init__`。

---

## 2. `__init__` 与 `self`

- `__init__`：创建对象时自动执行的初始化函数，不需要手动调用，也不能 `return` 值。
- `self`：正在被创建 / 操作的那个对象。`self.title = title` 就是把参数存到对象身上。
- 调用方法时不用传 `self`：`note.matches("Core")`，Python 自动把 `note` 塞进去。

### 为什么有的函数有 `__init__`，有的没有

| 写在哪 | 是什么 | 有 `__init__` 吗 |
|---|---|---|
| 文件顶层 `def search_notes()` | 普通函数 | 不可能有，它不是类 |
| 类里 `def matches(self, ...)` | 普通方法 | 通常没有，只有名字叫 `__init__` 的特殊 |
| 类里 `def __init__(self, ...)` | 构造函数 | 创建对象时自动执行 |
| `class Empty: pass` | 合法空类 | 不写就用默认的空初始化 |
| `@dataclass` 的类 | 数据结构 | 自动生成，所以源码里看不到 |

结论：`__init__` 不是"每个函数都要有"，而是"类需要初始化字段时才写"。

---

## 3. `@dataclass`

```python
from dataclasses import dataclass

@dataclass
class Note:
    title: str
    tag: str
```

等价于手写 `__init__`，并额外自动生成：

- `__repr__`：打印时显示字段，如 `Note(title='买咖啡豆', tag='生活')`
- `__eq__`：按字段值比较两个对象

类体里只写"字段名: 类型"，不写 `self`。需要额外逻辑时，仍可以在类里定义普通方法。

仓库里 `src/yai_core/types.py` 的 `ToolSpec`、`ChatMessage` 都是 dataclass，所以看不到 `__init__`。

---

## 4. 对象 vs 字典

| 类型 | 取值 | 拼错时 |
|---|---|---|
| 字典 | `notes["周报"]` / `.get()` | `KeyError`（或返回默认值） |
| 对象 | `note.title` | `AttributeError` |

对象能点出什么，完全由类里定义的字段和方法决定。

---

## 5. 列表推导（练习里用到）

```python
return [note for note in notes if note.tag == tag]
```

读作："对 `notes` 里每个 `note`，若 `note.tag` 等于 `tag`，就保留它。"
等价于"建一个空列表 → 循环 → 满足条件就 append"。

---

## 6. ToolSpec：工具的岗位说明书

[types.py](../../src/yai_core/types.py) 里的 dataclass，一条工具的全部信息：

| 字段 | 作用 |
|---|---|
| `name` | 工具名，模型调用时用它 |
| `description` | 给模型看的职责说明（来自 docstring） |
| `input_schema` | JSON Schema：参数名、类型、哪些必填 |
| `handler` | 真正执行的函数；组合工具 / 代码工具为 `None` |
| `source` | 来源：`native` / `openapi` / `mcp` / `composite` / `code` |

三个环节：`build_spec(普通函数)` 生成 → `llm_schema()` 给模型看 → 执行器按 `name` 找到并调用 `handler`。

一句话：**ToolSpec = 身份证 + 使用说明 + 执行入口。**

---

## 7. 易错点

1. **对象不能用 `.get()`**：`.get` 是字典的方法；对象用 `.字段名`。
2. **字段名拼错**：`note.lable` 抛 `AttributeError`，程序立即中断。
3. **dataclass 里写 `self`**：类体只写"字段名: 类型"，`self` 只在方法里出现。
4. **同名函数覆盖**（第 1 课）：这个规则对方法同样适用。

---

## 8. 自检

- `class` 和 `Note(...)` 的区别是什么？
- `__init__` 什么时候执行？为什么不能手动调用？
- 为什么有的类看不到 `__init__`？
- 字典拼错键和对象拼错字段，报错有什么不同？
- `self` 是什么？调用方法时为什么不用传？
- ToolSpec 的四个核心字段分别装什么？

---

## 9. 对应仓库

- 数据结构：`src/yai_core/types.py`（`ToolSpec`、`ChatMessage`、`ModelResponse`、`AgentEvent`）
- 业务对象与函数：`examples/host_a_notes/capabilities.py`
