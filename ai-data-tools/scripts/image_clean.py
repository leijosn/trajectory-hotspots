"""图像数据清洗：分辨率过滤 + 模糊检测 + 感知哈希去重，输出保留清单与统计报告。

用法：
    python3 scripts/image_clean.py --src data/raw --dst data/clean --report data/report.csv

先标定模糊阈值：
    python3 scripts/image_clean.py --src data/raw --dst data/clean --report data/report.csv --calibrate

规则（阈值可调）：
    --min-side    最短边下限，低于视为过小图（默认 256）
    --blur-thresh 拉普拉斯方差下限，低于视为模糊（默认 30，按测试集分布标定）
    --ham-dist    感知哈希汉明距离阈值，<= 该值视为重复（默认 6）
"""
from __future__ import annotations

import argparse
import csv
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def dhash(img: Image.Image, size: int = 8) -> int:
    """差值感知哈希：对灰度缩略图逐像素比较相邻差值，抗缩放和轻微调色。"""
    small = img.convert("L").resize((size + 1, size), Image.BILINEAR)
    px = np.asarray(small, dtype=np.int16)
    bits = (px[:, 1:] > px[:, :-1]).flatten()
    value = 0
    for b in bits:
        value = (value << 1) | int(b)
    return value


def ham(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def blur_score(img: Image.Image) -> float:
    """拉普拉斯方差：值越低越模糊。"""
    gray = np.asarray(img.convert("L").resize((256, 256), Image.BILINEAR), dtype=np.float64)
    lap = (
        -4 * gray[1:-1, 1:-1]
        + gray[:-2, 1:-1]
        + gray[2:, 1:-1]
        + gray[1:-1, :-2]
        + gray[1:-1, 2:]
    )
    return float(lap.var())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    ap.add_argument("--report", required=True)
    ap.add_argument("--min-side", type=int, default=256)
    ap.add_argument("--blur-thresh", type=float, default=30.0)
    ap.add_argument("--ham-dist", type=int, default=6)
    ap.add_argument("--calibrate", action="store_true", help="只统计模糊分数分布，用于确定阈值")
    args = ap.parse_args()

    src, dst = Path(args.src), Path(args.dst)
    dst.mkdir(parents=True, exist_ok=True)

    files = sorted(p for p in src.rglob("*") if p.suffix.lower() in EXTS)

    if args.calibrate:
        scores = []
        for p in files:
            try:
                with Image.open(p) as img:
                    img.load()
                    if min(img.size) >= args.min_side:
                        scores.append(blur_score(img))
            except Exception:
                continue
        if not scores:
            print("没有可用于标定的图片")
            return
        arr = np.asarray(scores)
        for q in (1, 5, 10, 25, 50):
            print(f"P{q:<2} 模糊分数 = {np.percentile(arr, q):.1f}")
        print(f"建议阈值取 P5~P10 之间，样本 {arr.size} 张")
        return

    kept_hashes: list[tuple[int, Path]] = []
    rows = []
    stats = {"total": len(files), "kept": 0, "too_small": 0, "blurry": 0, "duplicate": 0, "broken": 0}

    for p in files:
        try:
            with Image.open(p) as img:
                img.load()
                w, h = img.size
                if min(w, h) < args.min_side:
                    stats["too_small"] += 1
                    rows.append([p.name, w, h, "", "", "too_small"])
                    continue
                score = blur_score(img)
                if score < args.blur_thresh:
                    stats["blurry"] += 1
                    rows.append([p.name, w, h, f"{score:.1f}", "", "blurry"])
                    continue
                hv = dhash(img)
        except Exception:
            stats["broken"] += 1
            rows.append([p.name, "", "", "", "", "broken"])
            continue

        dup_of = next((q.name for hq, q in kept_hashes if ham(hv, hq) <= args.ham_dist), None)
        if dup_of:
            stats["duplicate"] += 1
            rows.append([p.name, w, h, f"{score:.1f}", dup_of, "duplicate"])
            continue

        kept_hashes.append((hv, p))
        stats["kept"] += 1
        rows.append([p.name, w, h, f"{score:.1f}", "", "kept"])
        shutil.copy2(p, dst / p.name)

    report = Path(args.report)
    report.parent.mkdir(parents=True, exist_ok=True)
    with report.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["file", "width", "height", "blur_score", "duplicate_of", "decision"])
        writer.writerows(rows)

    total = max(stats["total"], 1)
    print(f"总计 {stats['total']} 张")
    print(f"保留 {stats['kept']} 张（{stats['kept'] / total:.1%}）")
    print(f"过小 {stats['too_small']} 张 / 模糊 {stats['blurry']} 张 / 重复 {stats['duplicate']} 张 / 损坏 {stats['broken']} 张")
    print(f"去重率 {stats['duplicate'] / total:.1%}，清洗报告：{report}")


if __name__ == "__main__":
    main()
