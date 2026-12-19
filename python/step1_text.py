# -*- coding: utf-8 -*-
"""第 1 步 · 最小可运行：只让模型吐两条文本向量

跑法（在 A:\visualstudio\cpp_data\PythonApplication1 下）：
    python -X utf8 step1_text.py

本地模型已完整（4 GB 权重 + tokenizer + pooling 配置），不联网。
"""

import os
import time

# 本地路径。注意是 r"" 原始字符串，否则 \m \q 会被当转义序列
MODEL_DIR = r"A:\models\qwen3-vl-embedding-2b"

import numpy as np
import torch
from sentence_transformers import SentenceTransformer

print("torch:", torch.__version__, "| cuda:", torch.cuda.is_available())

# ① 加载：读 config.json + model.safetensors，按 modules.json 拼成流水线
#    model_kwargs 只管加载精度，跟"传什么数据"无关
t0 = time.time()
model = SentenceTransformer(
    MODEL_DIR,
    device="cuda",
    model_kwargs={"dtype": torch.bfloat16},
)
print(f"loaded in {time.time() - t0:.1f}s\n")

# 看清楚它被拼成了什么：Transformer -> Pooling -> Normalize
print(model)
print("dim =", model.get_embedding_dimension())
print()

# ② 传数据：一个 list 进去，一个矩阵出来，每行一条
texts = ["海边日落", "一份打印的文档"]
emb = model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)

print("输入 =", texts)
print("shape =", emb.shape, "dtype =", emb.dtype)
print("每行模长 =", np.linalg.norm(emb, axis=1))   # 全 1.0 说明 Normalize 生效了

# ③ 相似度：归一化之后，点积就是余弦
#    两条不相干的文本，分数应该很低（0.1~0.4 之间）
print("两条不相干文本的相似度 =", round(float(emb[0] @ emb[1]), 4))

if torch.cuda.is_available():
    print("显存峰值 = {:.2f} GB".format(torch.cuda.max_memory_allocated() / 1e9))