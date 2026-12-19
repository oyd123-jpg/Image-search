# -*- coding: utf-8 -*-
"""第 2 步 · 传图片：图片和文本进同一个空间

跑法： python -X utf8 step2_media.py

核心只有一件事：搞清楚"图片"用什么形式喂给 encode()。
"""

import time

MODEL_DIR = r"A:\models\qwen3-vl-embedding-2b"
IMG_DIR = r"A:\desk\image"

import numpy as np
import torch
from PIL import Image
from sentence_transformers import SentenceTransformer

model = SentenceTransformer(
    MODEL_DIR,
    device="cuda",
    model_kwargs={"dtype": torch.bfloat16},
)

# ---------- 传图片的三种形式 ----------
# 形式 A: PIL.Image 对象          —— 本地文件走这个，最稳
# 形式 B: {"image": PIL.Image}    —— 显式声明模态，和文本混传时必须用
# 形式 C: 字符串 URL              —— 只对 http(s) 有效
#
# 坑：把本地路径字符串 r"A:\desk\image\1.jpg" 直接传进去，
#     它会被当成"一段文本"去编码，不报错，但结果是垃圾。
#     所以本地图必须先 open 成 PIL。

from pathlib import Path

files = sorted(Path(IMG_DIR).glob("*.jpg"))[:2]
images = [Image.open(p).convert("RGB") for p in files]
for p, im in zip(files, images):
    print(f"图片: {p.name}  {im.size[0]}x{im.size[1]}  mode={im.mode}")

# ---------- 两种模态一起编码 ----------
queries = ["海边日落", "一份打印的文档"]

t0 = time.time()
img_emb = model.encode(
    [{"image": im} for im in images],   # 形式 B，显式声明
    normalize_embeddings=True,
    convert_to_numpy=True,
)
t1 = time.time()
q_emb = model.encode(
    queries,                            # 纯字符串 = 文本，会自动套 default prompt
    normalize_embeddings=True,
    convert_to_numpy=True,
)
t2 = time.time()

print(f"\n图片: {len(images)} 张 / {t1-t0:.2f}s  ({(t1-t0)/len(images):.2f}s 每张)  shape={img_emb.shape}")
print(f"文本: {len(queries)} 条 / {t2-t1:.2f}s  shape={q_emb.shape}")

# ---------- 相似度 ----------
sims = q_emb @ img_emb.T
print("\n余弦相似度 (行=查询, 列=图片)")
print(" " * 14 + "".join(f"{p.name[:18]:>22}" for p in files))
for q, row in zip(queries, sims):
    print(f"{q:<14}" + "".join(f"{v:>20.4f}" for v in row))

print("\n显存峰值 = {:.2f} GB".format(torch.cuda.max_memory_allocated() / 1e9))