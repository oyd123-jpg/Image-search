# -*- coding: utf-8 -*-
"""第 3 步 · 批量索引：20 张图 -> 一个 .npy + 一份清单

跑法： python -X utf8 step3_index.py

产出放在 .\index\ 下：
  header.json   索引的"身份证"，换模型时靠它发现不匹配
  vectors.npy   (N, 2048) float32，每行一张图，已 L2 归一化
  meta.jsonl    每行一条记录，路径/大小/修改时间/宽高

为什么向量要先归一化：
  归一化后，余弦相似度 = 点积。查询时一次矩阵乘法算完，不用再算模长。
"""

import json
import time
from pathlib import Path

MODEL_DIR = r"A:\models\qwen3-vl-embedding-2b"
IMG_DIR = Path(r"A:\desk\image")
OUT_DIR = Path(__file__).parent / "index"
LONG_SIDE = 1280          # 对齐模型 max_pixels，第 2c 步实测得出的值
EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

import numpy as np
import torch
from PIL import Image
from sentence_transformers import SentenceTransformer


def open_ready(path: Path) -> Image.Image:
    """按第 2c 步的结论：draft 少解码 + thumbnail 控尺寸。"""
    im = Image.open(path)
    im.draft("RGB", (LONG_SIDE, LONG_SIDE))   # 让 JPEG 解码器降级解码
    im = im.convert("RGB")
    im.thumbnail((LONG_SIDE, LONG_SIDE))
    return im


def scan(root: Path):
    files = [p for p in root.rglob("*") if p.suffix.lower() in EXTS]
    return sorted(files, key=lambda p: str(p).lower())


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)

    files = scan(IMG_DIR)
    print(f"扫描到 {len(files)} 张图: {IMG_DIR}")
    if not files:
        raise SystemExit("没找到图片")

    model = SentenceTransformer(MODEL_DIR, device="cuda",
                                model_kwargs={"dtype": torch.bfloat16})
    dim = model.get_embedding_dimension()
    print(f"模型 dim = {dim}\n")

    vectors = []
    metas = []
    skipped = []
    t0 = time.time()

    for i, p in enumerate(files, 1):
        try:
            im = open_ready(p)
            w, h = im.size
            emb = model.encode(
                [{"image": im}],
                normalize_embeddings=True,      # 关键：归一化
                convert_to_numpy=True,
                batch_size=1,
                show_progress_bar=False,
            )[0]
        except Exception as e:
            skipped.append((str(p), f"{type(e).__name__}: {e}"))
            print(f"[{i}/{len(files)}] 跳过 {p.name}: {e}")
            continue

        vectors.append(emb)
        st = p.stat()
        metas.append({
            "id": len(metas),
            "path": str(p),
            "mtime": round(st.st_mtime, 3),
            "size": st.st_size,
            "w": w,
            "h": h,
        })
        if i % 5 == 0 or i == len(files):
            print(f"[{i}/{len(files)}] {p.name}  {(time.time()-t0)/i:.2f}s/张")

    elapsed = time.time() - t0
    mat = np.stack(vectors).astype(np.float32)

    np.save(OUT_DIR / "vectors.npy", mat)

    with open(OUT_DIR / "meta.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for m in metas:
            # ensure_ascii=False 才能让中文路径可读；不加会变成 \uXXXX
            f.write(json.dumps(m, ensure_ascii=False) + "\n")

    header = {
        "model": "Qwen3-VL-Embedding-2B",
        "model_dir": MODEL_DIR,
        "dim": int(dim),
        "dtype": "float32",
        "normalized": True,
        "pooling": "lasttoken",
        "prompt": "Represent the user's input.",
        "prefix_version": "q1",
        "img_long_side": LONG_SIDE,
        "count": int(mat.shape[0]),
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    with open(OUT_DIR / "header.json", "w", encoding="utf-8") as f:
        json.dump(header, f, ensure_ascii=False, indent=2)

    print(f"\n完成: {mat.shape[0]} 张 / {elapsed:.1f}s "
          f"({elapsed / max(mat.shape[0], 1):.2f}s 每张)")
    print(f"vectors.npy  shape={mat.shape} dtype={mat.dtype} "
          f"大小={mat.nbytes/1024:.0f} KB")
    print(f"每行模长 min={np.linalg.norm(mat, axis=1).min():.4f} "
          f"max={np.linalg.norm(mat, axis=1).max():.4f}")
    if skipped:
        print(f"\n跳过 {len(skipped)} 张:")
        for s, why in skipped:
            print(f"  {s}  {why}")
    print(f"\n输出目录: {OUT_DIR}")


if __name__ == "__main__":
    main()