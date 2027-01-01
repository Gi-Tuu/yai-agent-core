# 第 3 课：带状态的类、异常与 try/except

对应练习：`learning/day3/day3.py`

## 本课目标

能让一个对象"记住事情"（状态），能主动抛异常，并知道什么时候该捕获它。

---

## 1. 带状态的类

```python
class NoteStore:
    def __init__(self) -> None:
        self.notes: list[Note] = []
```

- `self.notes` 是挂在对象上的列表，对象活多久它活多久。
- 每次 `NoteStore()` 都会执行一次 `__init__`，得到一份**独立**的列表。
- 这就是"状态"：对象的方法可以读它、改它，下次调用还能看到上次的结果。

```python
store = NoteStore()
store.add(Note("Core 骨架", "完成 SPI 四契约"))
store.add(Note("买咖啡豆", "咖啡豆和牛奶"))
```

## 2. 常用列表操作

| 操作 | 写法 | 作用 |
|---|---|---|
| 追加 | `self.notes.append(note)` | 加到末尾 |
| 按下标取 | `self.notes[index]` | 越界会抛 `IndexError` |
| 按下标删 | `self.notes.pop(index)` | 删除并返回被删元素 |
| 长度 | `len(self.notes)` | 元素个数 |

## 3. 两个类分工

- `Note`：一条数据 + 判断方法 `matches`（数据自己知道怎么匹配）。
- `NoteStore`：一批数据 + 增删查（容器负责管理）。

这叫"职责分开"：数据结构管自己，容器管集合。仓库里的 `ToolSpec` 与 `ToolRegistry` 是同一种分工。

## 4. 主动抛异常

```python
def get(self, index: int) -> Note:
    if index < 0 or index >= len(self.notes):
        raise IndexError(f"没有第{index}条笔记。")
    return self.notes[index]
```

- `raise`：主动中断，把错误交给调用方。
- 选对异常类型：下标越界用 `IndexError`，参数值不合法用 `ValueError`，键不存在用 `KeyError`。
- 异常消息写清楚"哪里错了、错的值是什么"，排查时省时间。

## 5. try / except

```python
try:
    store.get(99)
except IndexError as e:
    print("抓到了：", e)
```

- `try` 里放"可能出错的代码"。
- `except` 只在对应异常发生时执行。
- `as e` 把异常对象接住，`e` 就是 `raise` 时写的那个消息。
- **没有 try 保护的异常会中断整个程序**，后面的代码不再执行——练习里第 40 行的 `store.get(99)` 就属于这种情况。

## 6. 什么时候捕获，什么时候让它炸

- 能处理、能给出替代方案 → 捕获（例如"找不到就返回空列表"）。
- 程序状态已经不对、继续跑只会更糟 → 让它抛出去，尽早暴露。

## 7. 易错点

1. **`__init__` 里忘了初始化列表**：`self.notes` 不存在，调用 `add` 会 `AttributeError`。
2. **在 `try` 外面调用会抛错的函数**：程序直接中断，后面的 `try` 根本轮不到。
3. **`except` 写太宽**：`except Exception` 会把真正的 bug 也吞掉，优先捕获具体类型。
4. **`pop` 返回被删元素**：不是返回 `None`，别丢掉有用的返回值。

## 8. 自检

- `self.notes` 和局部变量有什么区别？
- 两个 `NoteStore()` 对象会共享同一个列表吗？为什么？
- `raise` 和 `return` 有什么不同？
- 为什么练习里第 40 行之后的 `try/except` 没有执行？
- `except IndexError as e` 里的 `e` 是什么？

## 9. 对应仓库

- 容器与注册表：`src/yai_core/tools/registry.py`（`ToolRegistry` 的 `add` / `get` / `list`）
- 数据结构：`src/yai_core/types.py`
