# 第 1 课练习：字典、函数、类型注解
# 运行：.\.venv\Scripts\python.exe learning\day1.py

# 字典：键 -> 值。这里键是关键词，值是字符串列表。
notes = {"周报": ["Core 骨架", "工具调用"]}
notes2 = {"周报": ["Core 骨架", "工具调用"]}  # 第二个练习用，内容与 notes 相同


# class外的 def 定义函数；keyword: str 是参数及类型；-> list[str] 表示返回字符串列表
def search_notes(keyword: str) -> list[str]:
    # .get(键, 默认值)：键存在就返回值，不存在返回默认值 []，不会报错
    return notes.get(keyword, [])


# 改动 1：返回条数。len() 的结果是整数，所以返回类型是 int，不是 list[int]
def search_notes1(keyword: str) -> int:
    return len(notes.get(keyword, []))


# 改动 2：limit 是默认参数，不传时等于 2；[:limit] 是切片，取前 limit 个元素
def search_notes2(keyword: str, limit: int = 2) -> list[str]:
    return notes2.get(keyword, [])[:limit]


# 下面依次观察三个函数在不同输入下的输出
print(search_notes("周报"))    # ['Core 骨架', '工具调用']
print(search_notes("不存在"))  # []，因为 .get 的默认值是 []

print(search_notes1("周报"))    # 2
print(search_notes1("不存在"))  # 0

print(search_notes2("周报"))    # ['Core 骨架', '工具调用']（默认 limit=2）
print(search_notes2("不存在"))  # []
