# -*- coding: utf-8 -*-
"""qwen_embed.py —— 本地 Qwen3-VL-Embedding-2B 的统一调用入口

一个文件管三件事：
  1. 文本 -> 向量
  2. 图片 -> 向量（和文本在同一个空间，可以直接点积比相似度）
  3. 用一句话去一个图片目录里搜图（带缓存，第二次不用重新编码）

本地模型：A:\\models\\qwen3-vl-embedding-2b（4.25 GB 权重，离线可用）

常用命令（在本目录下跑；-X utf8 是为了让控制台不打乱中文）：
    python -X utf8 qwen_embed.py text "海边日落" "夜晚的星空"
    python -X utf8 qwen_embed.py text "今晚的星空照片" --prompt "Retrieve relevant images for the query."
    python -X utf8 qwen_embed.py image "A:\\desk\\image\\IMG_20220721_213805.jpg"
    python -X utf8 qwen_embed.py search "夜晚的星空" -d "A:\\desk\\image" -k 5
    python -X utf8 qwen_embed.py search "雪山上的高压电塔" -d "A:\\desk\\image" --rebuild

也可以当库用（不打印任何东西）：
    from qwen_embed import load_model, embed_texts, embed_images, search_images

    v = embed_texts(["海边日落"])                    # (1, 2048) float32，已归一化
    q = embed_images([r"A:\\desk\\image\\1.jpg"])     # (1, 2048)
    score = float(v[0] @ q[0])                        # 归一化后点积 = 余弦

三个必须知道的点（代码里都照做了）：
  * 本地图片一定要先 Image.open() 成 PIL 对象再传；直接把路径字符串塞给
    encode() 不报错，但会被当成"一段文本"编码，结果是垃圾。
  * 所有向量都做了 L2 归一化，所以余弦相似度 = 点积，一次矩阵乘法算完。
  * 图片先 draft + thumbnail 缩到长边 1280 再喂，和模型内部的 max_pixels
    对齐，省解码时间，向量几乎不变（step2c 实测）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps

# ---------------------------------------------------------------- 配置

MODEL_DIR = Path(r"A:\models\qwen3-vl-embedding-2b")
LONG_SIDE = 1280        # 对齐模型的 max_pixels：等于 1000 张图跑 6 分钟还是 28 分钟
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
CACHE_VERSION = 2   # 预处理策略变了就加 1，旧缓存自动失效

# 手机原图动辄 1 亿像素，Pillow 默认 8900 万像素的"炸弹"告警会刷屏。
# 这里只是放宽阈值，不是关掉保护。
Image.MAX_IMAGE_PIXELS = 400_000_000

_MODEL = None           # 进程内只加载一次，重复调用复用


# ---------------------------------------------------------------- 模型

def pick_device(device: str = "auto") -> str:
    if device and device != "auto":
        return device
    return "cuda" if torch.cuda.is_available() else "cpu"


def _silence_libs() -> None:
    """关掉加载权重时的进度条和 INFO 日志，让 CLI 输出干净。"""
    import logging
    for name in ("", "transformers", "sentence_transformers", "huggingface_hub"):
        logging.getLogger(name).setLevel(logging.WARNING)
    try:
        from transformers.utils import logging as hf_logging
        hf_logging.disable_progress_bar()
        hf_logging.set_verbosity_error()
    except Exception:
        pass

    # ST 每次加载都会 warning 一句"默认 prompt 已启用"，无害但吵，只丢这一条
    class _DropDefaultPrompt(logging.Filter):
        def filter(self, record):
            return "Default prompt name is set to" not in record.getMessage()

    st_logger = logging.getLogger("sentence_transformers.base.model")
    if not any(isinstance(f, _DropDefaultPrompt) for f in st_logger.filters):
        st_logger.addFilter(_DropDefaultPrompt())


def load_model(model_dir: Path | str = MODEL_DIR,
               device: str = "auto",
               dtype: str = "auto"):
    """加载 SentenceTransformer 流水线：Transformer -> Pooling(lasttoken) -> Normalize。

    dtype="auto"：有显卡用 bfloat16（2B 模型约 4.3 GB 显存），纯 CPU 用 float32。
    """
    global _MODEL
    if _MODEL is not None:
        return _MODEL

    _silence_libs()
    from sentence_transformers import SentenceTransformer

    dev = pick_device(device)
    model_kwargs = {}
    if dev.startswith("cuda"):
        if dtype in ("auto", "bf16"):
            model_kwargs["dtype"] = torch.bfloat16
        elif dtype == "fp16":
            model_kwargs["dtype"] = torch.float16
        elif dtype != "fp32":
            raise ValueError(f"不认识的 dtype: {dtype}（可选 auto/bf16/fp16/fp32）")

    _MODEL = SentenceTransformer(str(model_dir), device=dev,
                                 model_kwargs=model_kwargs or None)
    _MODEL.eval()
    _silence_libs()          # 有的库 import 时会 basicConfig，再压一次
    return _MODEL


def embedding_dim(model=None) -> int:
    return int((model or load_model()).get_embedding_dimension())


# ---------------------------------------------------------------- 编码

def embed_texts(texts, prompt: str | None = None, batch_size: int = 8,
                model=None) -> np.ndarray:
    """一批文本 -> (N, 2048) float32，已 L2 归一化。

    prompt=None 时用模型默认指令 "Represent the user's input."；
    检索场景建议换成自己的英文指令，比如
    "Retrieve relevant images for the query."（英文效果略好）。
    """
    m = model or load_model()
    texts = list(texts)
    if not texts:
        return np.zeros((0, embedding_dim(m)), dtype=np.float32)

    kwargs = {"prompt": prompt} if prompt else {}
    vecs = m.encode(texts, normalize_embeddings=True, convert_to_numpy=True,
                    batch_size=batch_size, show_progress_bar=False, **kwargs)
    return np.asarray(vecs, dtype=np.float32)


def open_ready(path: Path | str, long_side: int = LONG_SIDE) -> Image.Image:
    """按 step2c 的结论读图：draft 让 JPEG 只解 1/2~1/8，再 thumbnail 兜底。"""
    im = Image.open(path)
    try:
        im.draft("RGB", (long_side, long_side))   # 对 JPEG 有效，其他格式忽略
    except Exception:
        pass
    im = im.convert("RGB")
    im.thumbnail((long_side, long_side))
    # 手机竖拍的照片靠 EXIF 里的方向标记，不翻转的话模型看到的是"躺着"的图
    return ImageOps.exif_transpose(im)


def embed_images(images, long_side: int = LONG_SIDE, batch_size: int = 1,
                 model=None) -> np.ndarray:
    """一批图片 -> (N, 2048) float32，已归一化。

    images 里每项可以是：PIL.Image 对象、本地路径（str / Path）。
    本地路径会自己 open + 缩放；不要指望直接传字符串给 encode()。
    """
    m = model or load_model()
    items = []
    for it in images:
        im = it if isinstance(it, Image.Image) else open_ready(it, long_side)
        items.append({"image": im})    # 显式声明模态，和文本混传时才不会歧义
    if not items:
        return np.zeros((0, embedding_dim(m)), dtype=np.float32)

    vecs = m.encode(items, normalize_embeddings=True, convert_to_numpy=True,
                    batch_size=batch_size, show_progress_bar=False)
    return np.asarray(vecs, dtype=np.float32)


# ---------------------------------------------------------------- 图片目录索引（带缓存）

def scan_images(root: Path | str) -> list[Path]:
    root = Path(root)
    files = [p for p in root.rglob("*") if p.suffix.lower() in IMG_EXTS]
    return sorted(files, key=lambda p: str(p).lower())


def _cache_file(image_dir: Path, cache_dir: Path | None) -> Path:
    base = Path(cache_dir) if cache_dir else Path(__file__).parent / "index_cache"
    base.mkdir(parents=True, exist_ok=True)
    # 用 sha1 而不是内置 hash()：hash() 每个进程的随机种子不同，缓存会永远命中不了
    key = hashlib.sha1(str(image_dir.resolve()).encode("utf-8")).hexdigest()[:10]
    return base / f"index_{key}.npz"


def _read_cache(path: Path, dim: int) -> dict[str, tuple[float, int, np.ndarray]]:
    """返回 {路径: (mtime, size, 向量)}；文件不存在或模型/维度不符就当空缓存。"""
    if not path.exists():
        return {}
    try:
        # 必须用 with 关掉句柄：Windows 上句柄没放，后面 np.savez 同一个文件会权限错误
        with np.load(path, allow_pickle=False) as z:
            if int(z["version"]) != CACHE_VERSION or int(z["dim"]) != dim:
                return {}
            if str(z["model_dir"]) != str(MODEL_DIR):
                return {}
            paths = [str(p) for p in z["paths"]]
            mtimes = [float(x) for x in z["mtimes"]]
            sizes = [int(x) for x in z["sizes"]]
            vectors = list(z["vecs"])
        return {p: (mt, sz, vec)
                for p, mt, sz, vec in zip(paths, mtimes, sizes, vectors)}
    except Exception:
        return {}


def build_index(image_dir: Path | str, long_side: int = LONG_SIDE,
                cache_dir: Path | None = None, rebuild: bool = False,
                model=None) -> tuple[list[Path], np.ndarray]:
    """把一个目录里的图片编码成 (N, 2048) 矩阵；没变过的图片直接复用缓存。"""
    image_dir = Path(image_dir)
    files = scan_images(image_dir)
    if not files:
        raise SystemExit(f"目录里没有图片: {image_dir}")

    m = model or load_model()
    dim = embedding_dim(m)
    cache_path = _cache_file(image_dir, cache_dir)
    old = {} if rebuild else _read_cache(cache_path, dim)

    vecs = np.zeros((len(files), dim), dtype=np.float32)
    todo: list[int] = []
    for i, p in enumerate(files):
        st = p.stat()
        mtime, size = round(st.st_mtime, 3), st.st_size
        hit = old.get(str(p))
        if hit and hit[0] == mtime and hit[1] == size:
            vecs[i] = hit[2]
        else:
            todo.append(i)

    reused = len(files) - len(todo)
    print(f"图片 {len(files)} 张，复用缓存 {reused} 张，需要编码 {len(todo)} 张")

    t0 = time.time()
    for n, i in enumerate(todo, 1):
        im = open_ready(files[i], long_side)
        vecs[i] = embed_images([im], long_side=long_side, model=m)[0]
        if n % 5 == 0 or n == len(todo):
            print(f"  [{n}/{len(todo)}] {files[i].name}  "
                  f"{(time.time() - t0) / n:.2f}s/张", flush=True)

    if todo:
        np.savez(cache_path,
                 version=np.array(CACHE_VERSION),
                 model_dir=np.array(str(MODEL_DIR)),
                 dim=np.array(dim, dtype=np.int64),
                 paths=np.array([str(p) for p in files]),
                 mtimes=np.array([round(p.stat().st_mtime, 3) for p in files], dtype=np.float64),
                 sizes=np.array([p.stat().st_size for p in files], dtype=np.int64),
                 vecs=vecs)
        print(f"缓存已写入: {cache_path}")

    return files, vecs


def search_images(query: str, image_dir: Path | str, k: int = 5,
                  prompt: str | None = None, long_side: int = LONG_SIDE,
                  cache_dir: Path | None = None, rebuild: bool = False,
                  model=None) -> list[tuple[Path, float]]:
    """文本 -> 图片检索，返回 [(路径, 余弦相似度)]，按分数从高到低。"""
    m = model or load_model()
    files, vecs = build_index(image_dir, long_side=long_side, cache_dir=cache_dir,
                              rebuild=rebuild, model=m)
    q = embed_texts([query], prompt=prompt, model=m)[0]
    scores = vecs @ q                       # 都已归一化 -> 点积就是余弦
    order = np.argsort(-scores)[:max(1, k)]
    return [(files[i], float(scores[i])) for i in order]


# ---------------------------------------------------------------- 输出小工具

def _dw(s: str) -> int:
    """字符串在终端里占几列（中文/全角算 2）。"""
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in s)


def _fmt_table(headers: list[str], rows: list[list[str]], align_right: set[int] = frozenset()) -> str:
    widths = [_dw(h) for h in headers]
    for row in rows:
        for j, cell in enumerate(row):
            widths[j] = max(widths[j], _dw(cell))

    def line(cells):
        parts = []
        for j, cell in enumerate(cells):
            pad = " " * (widths[j] - _dw(cell))
            parts.append(pad + cell if j in align_right else cell + pad)
        return "  ".join(parts)

    out = [line(headers), "  ".join("-" * w for w in widths)]
    out += [line(r) for r in rows]
    return "\n".join(out)


def _check_gpu(tag: str = "") -> None:
    if torch.cuda.is_available():
        used = torch.cuda.max_memory_allocated() / 1e9
        print(f"{tag}显存峰值 = {used:.2f} GB")


# ---------------------------------------------------------------- 子命令

def cmd_text(args) -> int:
    t0 = time.time()
    vecs = embed_texts(args.texts, prompt=args.prompt,
                       batch_size=args.batch_size, model=load_model(device=args.device))
    dt = time.time() - t0
    norms = np.linalg.norm(vecs, axis=1)

    print(f"输入 {len(args.texts)} 条文本 | dim={vecs.shape[1]} dtype={vecs.dtype} "
          f"| {dt:.2f}s")
    print(f"每行模长 min={norms.min():.4f} max={norms.max():.4f}（1.0 = 归一化生效）")
    print(_fmt_table(["#", "文本"], [[str(i), t] for i, t in enumerate(args.texts)],
                     align_right={0}))

    if len(vecs) > 1:
        sims = vecs @ vecs.T
        print("\n两两余弦相似度：")
        rows = [[f"[{i}] {t[:20]}"] + [f"{v:6.3f}" for v in row]
                for i, (t, row) in enumerate(zip(args.texts, sims))]
        print(_fmt_table([""] + [f"[{i}]" for i in range(len(vecs))], rows,
                         align_right=set(range(1, len(vecs) + 1))))

    if args.show:
        print("\n每条向量的前 6 维：")
        for t, v in zip(args.texts, vecs):
            print(f"  {t[:16]:<16} {np.array2string(v[:6], precision=4)}")

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.suffix == ".npy":
            np.save(out, vecs)
        else:
            payload = [{"text": t, "vector": v.round(6).tolist()}
                       for t, v in zip(args.texts, vecs)]
            out.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        print(f"\n已保存: {out}")

    _check_gpu("")
    return 0


def cmd_image(args) -> int:
    paths = [Path(p) for p in args.paths]
    missing = [str(p) for p in paths if not p.exists()]
    if missing:
        raise SystemExit("找不到文件:\n  " + "\n  ".join(missing))

    t0 = time.time()
    vecs = embed_images(paths, long_side=args.long_side, batch_size=args.batch_size,
                        model=load_model(device=args.device))
    dt = time.time() - t0
    norms = np.linalg.norm(vecs, axis=1)

    print(f"输入 {len(paths)} 张图片 | dim={vecs.shape[1]} dtype={vecs.dtype} "
          f"| {dt:.2f}s ({dt / len(paths):.2f}s/张)")
    print(f"每行模长 min={norms.min():.4f} max={norms.max():.4f}")
    rows = []
    for p, v in zip(paths, vecs):
        im = Image.open(p)
        rows.append([p.name, f"{im.size[0]}x{im.size[1]}", im.mode])
    print(_fmt_table(["文件", "原图尺寸", "mode"], rows, align_right={1}))

    if len(vecs) > 1:
        sims = vecs @ vecs.T
        print("\n图片两两余弦相似度（同一张跟自己比 = 1.000）：")
        rows = [[f"[{i}] {p.name[:18]:<18}"] + [f"{v:6.3f}" for v in row]
                for i, (p, row) in enumerate(zip(paths, sims))]
        print(_fmt_table([""] + [f"[{i}]" for i in range(len(vecs))], rows,
                         align_right=set(range(1, len(vecs) + 1))))

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        np.save(out, vecs)
        print(f"\n已保存: {out}  shape={vecs.shape}")

    _check_gpu("")
    return 0


def cmd_search(args) -> int:
    image_dir = Path(args.dir)
    if not image_dir.is_dir():
        raise SystemExit(f"不是目录: {image_dir}")

    t0 = time.time()
    hits = search_images(args.query, image_dir, k=args.top, prompt=args.prompt,
                         long_side=args.long_side, cache_dir=args.cache_dir,
                         rebuild=args.rebuild,
                         model=load_model(device=args.device))
    dt = time.time() - t0

    print(f"\n查询: {args.query}")
    print(f"目录: {image_dir}   Top {len(hits)}   用时 {dt:.2f}s\n")
    rows = [[f"{i}", f"{score:.4f}", p.name, str(p.parent)]
            for i, (p, score) in enumerate(hits, 1)]
    print(_fmt_table(["#", "相似度", "文件", "目录"], rows, align_right={0, 1}))

    best = hits[0][1] if hits else 0.0
    print(f"\n最高分 {best:.4f}（<0.2 基本不相关，>0.35 通常算命中，仅供参考）")

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        payload = {"query": args.query, "model": "Qwen3-VL-Embedding-2B",
                   "results": [{"path": str(p), "score": round(s, 6)}
                               for p, s in hits]}
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        print(f"已保存: {out}")

    _check_gpu("")
    return 0


# ---------------------------------------------------------------- 命令行

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="qwen_embed.py",
        description="调用本地 Qwen3-VL-Embedding-2B：文本向量 / 图片向量 / 用文字搜图",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("常用命令")[0],
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    def add_common(sp):
        sp.add_argument("--device", default="auto", help="auto / cuda / cuda:0 / cpu")
        sp.add_argument("-o", "--out", default=None,
                        help="把结果存成文件（向量用 .npy，其他用 .json）")

    pt = sub.add_parser("text", help="文本 -> 向量")
    pt.add_argument("texts", nargs="+", help="一到多条文本")
    pt.add_argument("--prompt", default=None,
                    help='自定义英文指令，如 "Retrieve relevant images for the query."')
    pt.add_argument("--batch-size", type=int, default=8)
    pt.add_argument("--show", action="store_true", help="打印每条向量的前几维")
    add_common(pt)
    pt.set_defaults(func=cmd_text)

    pi = sub.add_parser("image", help="图片 -> 向量")
    pi.add_argument("paths", nargs="+", help="本地图片路径（会先缩到长边 1280）")
    pi.add_argument("--long-side", type=int, default=LONG_SIDE,
                    help="喂给模型前的长边，默认 1280")
    pi.add_argument("--batch-size", type=int, default=1)
    add_common(pi)
    pi.set_defaults(func=cmd_image)

    ps = sub.add_parser("search", help="用一句话在图片目录里搜图")
    ps.add_argument("query", help="查询文本，比如 夜晚的星空")
    ps.add_argument("-d", "--dir", required=True, help="图片目录")
    ps.add_argument("-k", "--top", type=int, default=5, help="返回前几张，默认 5")
    ps.add_argument("--prompt", default=None, help="自定义查询指令")
    ps.add_argument("--long-side", type=int, default=LONG_SIDE)
    ps.add_argument("--cache-dir", default=None, help="索引缓存目录，默认 ./index_cache")
    ps.add_argument("--rebuild", action="store_true", help="忽略缓存重新编码全部图片")
    add_common(ps)
    ps.set_defaults(func=cmd_search)

    return p


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())