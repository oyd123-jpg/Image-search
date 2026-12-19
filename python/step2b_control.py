# -*- coding: utf-8 -*-
"""第 2b 步 · 对照实验：证明低分不是 bug，是图真的不匹配

刚才那两张图我看了：
  IMG_20211226_100558  雾中的雪山 + 输电塔（也像结冰的树）
  IMG_20220721_213805  夜晚星空 + 屋顶 + 电线

所以 "海边日落" / "一份打印的文档" 打分 0.10~0.17 是**正确行为**，不是坏了。

这次换成能对上的中文查询，看分数会不会跳上去。
跑法： python -X utf8 step2b_control.py
"""

import time
from pathlib import Path

MODEL_DIR = r"A:\models\qwen3-vl-embedding-2b"
IMG_DIR = r"A:\desk\image"

import torch
from PIL import Image
from sentence_transformers import SentenceTransformer

model = SentenceTransformer(MODEL_DIR, device="cuda",
                            model_kwargs={"dtype": torch.bfloat16})

# 只取这两张已经知道内容的图
names = ["IMG_20211226_100558.jpg", "IMG_20220721_213805.jpg"]
files = [Path(IMG_DIR) / n for n in names]
images = [Image.open(p).convert("RGB") for p in files]

# 每条查询后面标注"应该"命中哪张，方便你对答案
queries = [
    "夜晚的星空",          # 应该 -> IMG_20220721
    "雪山和高压电塔",       # 应该 -> IMG_20211226
    "海边日落",            # 两张都不该命中
    "一份打印的文档",        # 两张都不该命中
]

t0 = time.time()
img_emb = model.encode([{"image": im} for im in images],
                       normalize_embeddings=True, convert_to_numpy=True, batch_size=1)
print(f"图片编码 {time.time()-t0:.2f}s")

q_emb = model.encode(queries, normalize_embeddings=True, convert_to_numpy=True)
sims = q_emb @ img_emb.T

print("\n余弦相似度 (行=查询, 列=图片)")
print(" " * 22 + "".join(f"{p.name[:20]:>24}" for p in files))
for q, row in zip(queries, sims):
    print(f"{q:<20}" + "".join(f"{v:>22.4f}" for v in row))

print("\n看图搜图（同一张和自己比应该是 1.0）")
ii = img_emb @ img_emb.T
print(ii)