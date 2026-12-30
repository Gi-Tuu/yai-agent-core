# YAI 学习笔记

> 一天一个文件夹：`dayN/` 里放当天的 `dayN.py` 和 `dayN.md`。
> 本目录已被 `.gitignore` 忽略，不会进入仓库提交。

## 学习进度

- [x] 第 1 课：函数、字典、类型注解 → [day1/day1.md](day1/day1.md)
- [x] 第 2 课：类与 dataclass → [day2/day2.md](day2/day2.md)
- [x] 第 3 课：带状态的类、异常与 try/except → [day3/day3.md](day3/day3.md)
- [ ] 第 4 课：异步与 await（进行中）→ `day4/day4.py`

## 目录约定

```
learning/
├── 00-index.md
├── day1/
│   ├── day1.py      # 当天练习
│   └── day1.md      # 当天综合笔记
├── day2/
│   ├── day2.py
│   └── day2.md
├── day3/
│   ├── day3.py
│   └── day3.md
└── day4/            # 今天
```

## 固定流程

1. 每天结束在 `dayN/` 下新建 `dayN.md`，写当天知识点、易错点、自检题。
2. 同时给 `dayN/dayN.py` 补中文注释，逻辑不改。
3. 运行命令统一为 `.\.venv\Scripts\python.exe learning\dayN\dayN.py`。
4. 仓库 `src/` 永远不动。
