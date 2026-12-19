# -*- coding: utf-8 -*-
"""第 2c 步 · 找出正确的缩放策略（这决定 1000 张要跑 28 分钟还是 6 分钟）

模型自己的 max_pixels = 1310720（约 1280x1024），意思是：
不管你喂多大的图，它内部都会缩到这个尺寸再算。

那我们的问题就变成：**能不能提前缩，让 PIL 少解码？**
你的照片是 1.08 亿像素，全量解码本身就慢。

三种做法对比：
  A 原样传      —— 让模型内部缩
  B thumbnail   —— 先全量解码，再缩
  C draft       —— 让 JPEG 解码器直接按 1/8 出图，跳过大部分像素（关键）

跑法： python -X utf8 step2c_resize_bench.py
"""

import time
from pathlib import Path

MODEL_DIR = r"A:\models\qwen3-vl-embedding-2b"
IMG_DIR = r"A:\desk\image"
LONG_SIDE = 1280   # 对齐 max_pixels 的等效长边

import torch
import numpy as np
from PIL import Image
from sentence_transformers import SentenceTransformer

model = SentenceTransformer(MODEL_DIR, device="cuda",
                            model_kwargs={"dtype": torch.bfloat16})

files = sorted(Path(IMG_DIR).glob("*.jpg"))[:3]


def open_native(p):
    return Image.open(p).convert("RGB")


def open_thumbnail(p):
    im = Image.open(p).convert("RGB")
    im.thumbnail((LONG_SIDE, LONG_SIDE))
    return im


def open_draft(p):
    im = Image.open(p)
    # draft 让 JPEG 解码器按 1/2、1/4、1/8 直接解码，省掉大部分像素
    im.draft("RGB", (LONG_SIDE, LONG_SIDE))
    im = im.convert("RGB")
    im.thumbnail((LONG_SIDE, LONG_SIDE))
    return im


def bench(name, opener):
    torch.cuda.reset_peak_memory_stats()
    t0 = time.time()
    imgs = [opener(p) for p in files]
    t1 = time.time()
    emb = model.encode([{"image": im} for im in imgs],
                       normalize_embeddings=True, convert_to_numpy=True, batch_size=1)
    t2 = time.time()
    sizes = [f"{im.size[0]}x{im.size[1]}" for im in imgs]
    peak = torch.cuda.max_memory_allocated() / 1e9
    print(f"{name:<10} 解码 {t1-t0:5.2f}s | 编码 {t2-t1:5.2f}s | "
          f"单张 {(t2-t1)/len(imgs):5.2f}s | 显存 {peak:.2f}GB | {sizes[0]}")
    return emb


print("每张原图 12032x9024 = 1.08 亿像素\n")
eA = bench("A 原样", open_native)
eB = bench("B thumbnail", open_thumbnail)
eC = bench("C draft", open_draft)

# 关键：三种做法的向量是否一致？如果一致，就能放心用最快的
print("\n向量一致性（和 A 比的余弦，越接近 1 说明缩放策略无影响）")
for name, e in [("B thumbnail", eB), ("C draft", eC)]:
    sim = (eA * e).sum(axis=1) / (np.linalg.norm(eA, axis=1) * np.linalg.norm(e, axis=1))
    print(f"  {name:<12} {sim}")