# 第 1 课：函数、字典、类型注解

对应练习：`learning/day1/day1.py`

## 本课目标

能看懂并写出一条"输入关键词 → 返回列表"的函数，理解类型注解在项目里的作用。

---

## 1. 怎么运行

```powershell
.\.venv\Scripts\python.exe learning\day1\day1.py
```

- Python 从第一行开始，**从上往下**执行。
- `def` 只是登记函数，不会执行；调用（`search_notes(...)`）才执行。
- 常见错误：路径写错（`can't open file`）、括号/冒号不配对（`SyntaxError`）、缩进不一致（`IndentationError`）。

---

## 2. 变量与字典

```python
notes = {"周报": ["Core 骨架", "工具调用"]}
```

- `notes` 是变量名，`=` 是赋值。
- `{...}` 是字典（`dict`）：键（key）→ 值（value）。
- `["Core 骨架", "工具调用"]` 是列表（`list`），用位置取元素。
- 字典用键取元素。

三种取值方式：

| 写法 | 键/字段不存在时 |
|---|---|
| `notes["周报"]` | 抛 `KeyError` |
| `notes.get("周报", [])` | 返回默认值 `[]`，不报错 |
| `note.title`（对象） | 抛 `AttributeError` |

**口诀：方括号 / `.get()` 是字典的钥匙，`.字段名` 是对象的属性。**
对象没有 `.get()`，因为 `.get` 是字典类型才有的方法。

`.get(键, 默认值)` 的第二个参数是"找不到时给我什么"，不是"限制数量"。

---

## 3. 函数

```python
def search_notes(keyword: str) -> list[str]:
    return notes.get(keyword, [])
```

读作：定义一个叫 `search_notes` 的功能，接收一个文字参数 `keyword`，返回一个字符串列表。

| 片段 | 含义 |
|---|---|
| `def` | 开始定义函数 |
| `search_notes` | 函数名，调用时用它 |
| `(keyword: str)` | 形参名 + 类型 |
| `-> list[str]` | 返回类型 |
| `:` + 缩进 | 函数体开始 |
| `return` | 交回结果并结束函数；没有则返回 `None` |

**默认参数**：

```python
def search_notes(keyword: str, limit: int = 2) -> list[str]:
    return notes.get(keyword, [])[:limit]

search_notes("周报")      # limit 自动取 2
search_notes("周报", 1)   # limit 被覆盖为 1
```

默认参数只是"调用时可以省略"，**函数体必须真的使用它**，否则不起作用。

---

## 4. 类型注解与 `->`

- `keyword: str`：参数应为文字。
- `-> list[str]`：返回字符串列表。
- `-> int`：返回整数（`len()` 就是这种）。
- `-> None`：不返回任何东西。
- 代码里必须打 ASCII 的 `-` + `>`，不能打 Unicode 的 "→"，否则 `SyntaxError`。

注解不改变运行，是**说明书**；真正的检查靠 `mypy`。在本项目里，内核读这行说明书自动生成工具参数（JSON Schema），所以注解是"能力发现"的输入，不是装饰。

---

## 5. 切片

```python
items = ["a", "b", "c"]
items[:2]    # ['a', 'b']
items[1:]    # ['b', 'c']
```

`[:limit]` 常用于"最多返回 N 条"。

---

## 6. 易错点

1. **同名函数互相覆盖**：两个 `def search_notes` 同时存在，后定义的生效。
2. **参数不能写进调用括号**：`notes.get(keyword, [], limit=2)` 是错的。
3. **`len()` 返回整数**：应写 `-> int`，不是 `-> list[int]`。
4. **默认参数没生效**：只在 `def` 行声明、函数体没用它。
5. **改默认值看不出变化**：列表长度正好等于默认值，切片前后一样；要显式传参验证。

排查顺序：读报错最后一行 → 看行号 → 检查括号、冒号、缩进、拼写。

---

## 7. 自检

- `-> list[str]` 是什么意思？
- `.get()` 的第二个参数起什么作用？
- 为什么 `notes["不存在"]` 报错，而 `.get` 不报错？
- 默认参数 `limit=2` 为什么必须出现在函数体里才生效？
- 为什么改默认值后输出可能看起来没变？

---

## 8. 对应仓库

- 业务函数原形：`examples/host_a_notes/capabilities.py` 的 `search_notes`
- 类型说明书集中地：`src/yai_core/types.py`
