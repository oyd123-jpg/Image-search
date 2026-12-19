# Image-search

用自然语言（文字）搜索图片的桌面程序：**Qt 6 (QML) 界面 + C++ 管道通信 + Python 计算向量**。

## 架构

```
Main.qml (界面)
   │ Q_INVOKABLE
   ▼
Backend (桥接层：收发消息 / 存文件 / 分发协议)
   │ send / onMessage (命名管道 \\.\pipe\CppPythonLLM)
   ▼
PipeChannel + PipeThread / ScanThread / findThread
   │
   ▼
Python (SentenceTransformer 计算图片/文本向量)
```

流程：

1. **扫描建库**：输入图片目录 → C++ 遍历图片，把路径经命名管道发给 Python → Python 用多模态 embedding 模型算出向量发回 → C++ 写入 `vector.bin`（float32 原始字节）和 `path.json`（每行一个路径）。
2. **文字搜图**：输入查询文字 → 发给 Python 算出查询向量 → C++ 用 `findThread` 读回向量库，逐条计算余弦相似度 → 大于阈值的图片在界面中预览显示。

## 目录结构

```
.
├── CMakeLists.txt            # Qt / CMake 构建配置
├── main.cpp                  # 程序入口，装配 PipeChannel / Backend / PipeThread
├── Main.qml                  # 界面（输入框、按钮、结果预览列表）
├── backend.h / backend.cpp   # Backend：QML 接口、协议分发、文件读写
├── pipechannel.h / .cpp      # 命名管道服务端（连接/发送/读循环）
├── PipeThread.h / .cpp       # 后台线程：连接管道并读消息
├── scanthread.h / .cpp       # 后台线程：递归遍历图片目录并发送路径
├── findthread.h / .cpp       # 后台线程：读向量库并计算余弦相似度
├── fonts/                    # 界面字体 (Saira)
├── python/                   # Python 端（向量计算）
│   └── PythonApplication1.py # 主脚本：命名管道客户端 + embedding 模型
├── 代码结构说明.md            # 详细代码结构说明
└── README.md
```

## 运行环境

- **C++ / 界面**：Qt 6.12+（MinGW 64-bit），CMake 3.16+
- **Python**：Python 3.10+，依赖
  - `pywin32`
  - `torch`
  - `numpy`
  - `sentence-transformers`

## 运行方式

1. 修改 `python/PythonApplication1.py` 中的 `model_path` 为本地 embedding 模型路径（例如 `qwen3-vl-embedding-2b`）。
2. 先启动 Python 端：`python python/PythonApplication1.py`（等待连接）。
3. 用 Qt Creator 打开 `CMakeLists.txt` 构建并运行（或命令行 cmake 构建后运行 `appfile.exe`）。
4. 在界面输入图片目录并点击「扫描建库」，完成后输入文字点击「搜索」即可预览相似图片。

## 通信协议（命名管道，消息模式）

| 方向 | 内容 |
|---|---|
| C++ → Python | 图片路径（普通文本，无前缀）；查询文本前缀 `\x02` |
| Python → C++ | 图片向量：`\x01` + float32 字节；查询向量：纯 float32 字节（无前缀） |
