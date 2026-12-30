# 第 3 课练习：带状态的类、异常与 try/except
# 运行：.\.venv\Scripts\python.exe learning\day3\day3.py

from dataclasses import dataclass


# Note 只负责"一条数据"，matches 是挂在数据上的判断方法
@dataclass
class Note:
    title: str
    content: str

    def matches(self, keyword: str) -> bool:
        return keyword in self.title or keyword in self.content


# NoteStore 负责"管理一批笔记"：自己维护一个列表，这就是对象的状态
class NoteStore:
    def __init__(self) -> None:
        # 每个 NoteStore 对象都有自己独立的一份列表
        self.notes: list[Note] = []

    def add(self, note: Note) -> None:
        # append：把元素加到列表末尾
        self.notes.append(note)

    def search(self, keyword: str) -> list[Note]:
        # 遍历所有笔记，保留 matches 返回 True 的那些
        return [note for note in self.notes if note.matches(keyword)]

    def get(self, index: int) -> Note:
        # 越界检查：主动 raise 抛出异常，告诉调用方"这个下标不合法"
        if index < 0 or index >= len(self.notes):
            raise IndexError(f"没有第{index}条笔记。")
        return self.notes[index]

    def remove(self, index: int) -> None:
        if index < 0 or index >= len(self.notes):
            raise IndexError(f"没有第{index}条笔记。")
        # pop：按下标删除元素，并返回被删掉的那个元素
        self.notes.pop(index)


store = NoteStore()
store.add(Note("Core 骨架","完成 SPI 四契约"))
store.add(Note("买咖啡豆", "咖啡豆和牛奶"))

print(store.search("咖啡豆"))   # [Note(title='买咖啡豆', ...)]
print(store.search("不存在"))   # []
print(store.get(0))             # Note(title='Core 骨架', ...)

# 这一行没有 try 保护：抛出的 IndexError 会中断程序，
# 所以下面的 try/except 实际不会执行
store.get(99)

try:
    store.get(99)
except IndexError as e:
    # e 是异常对象，打印出来就是 raise 时写的消息
    print("抓到了：",e)
