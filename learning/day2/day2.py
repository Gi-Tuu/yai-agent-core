# 第 2 课练习：类、dataclass、列表推导、异常
# 运行：.\.venv\Scripts\python.exe learning\day2\day2.py

from dataclasses import dataclass


# @dataclass 自动生成 __init__ / 打印格式 / 相等比较；类体里只写字段名和类型
@dataclass
class Note:
    title: str
    tag: str
    content: str


# 用 类名(...) 创建对象；关键字参数让每个值对应哪个字段一目了然
notes = [
    Note(title="周一完成 Core 骨架",tag="周报",content="完成 SPI 四契约"),
    Note(title="买咖啡豆",tag="生活",content="咖啡豆和牛奶"),
]


# 列表推导式：[要保留的元素 for 元素 in 列表 if 条件]
# 读作"对 notes 里的每个 note，若 note.tag 等于 tag，就保留它"
def filter_by_tag(notes: list[Note],tag: str) -> list[Note]:
    return [note for note in notes if note.tag == tag]


# 遍历对象列表；note 是 Note 对象，用 .字段名 取字段
for note in notes:
    print(note.title,note.tag)

# 打印筛选结果；列表里的对象会用 dataclass 自动生成的格式显示
print(filter_by_tag(notes,"生活"))
# 故意把 title 拼成 lable：对象没有这个字段，会抛 AttributeError 并中断程序
print(notes[0].lable)
