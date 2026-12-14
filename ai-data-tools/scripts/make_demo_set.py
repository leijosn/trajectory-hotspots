"""生成图像清洗测试集：正常图 + 完全重复 + 近似重复 + 过小 + 模糊。

仅用于验证清洗脚本流程，不涉及任何真实业务数据。
运行：python scripts/make_demo_set.py
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

OUT = Path(__file__).resolve().parent.parent / "data" / "raw"
rng = np.random.default_rng(42)


def textured(w: int, h: int) -> Image.Image:
    base = rng.integers(60, 200, size=(h // 8, w // 8, 3), dtype=np.uint8)
    img = Image.fromarray(base).resize((w, h), Image.BILINEAR)
    return img.filter(ImageFilter.GaussianBlur(0.6))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    normal = [textured(640, 480) for _ in range(180)]
    for i, img in enumerate(normal):
        img.save(OUT / f"normal_{i:03d}.jpg", quality=88)

    # 完全重复：内容与已有图一致，仅重新编码
    for i, img in enumerate(normal[:40]):
        img.save(OUT / f"dup_{i:03d}.jpg", quality=88)

    # 近似重复：轻微裁剪 + 亮度微调
    for i, img in enumerate(normal[40:70]):
        w, h = img.size
        crop = img.crop((6, 6, w - 6, h - 6)).resize((w, h))
        crop.point(lambda v: min(255, v + 4)).save(OUT / f"near_{i:03d}.jpg", quality=88)

    # 过小图
    for i in range(25):
        textured(96, 72).save(OUT / f"tiny_{i:03d}.jpg", quality=85)

    # 模糊图
    for i in range(25):
        textured(640, 480).filter(ImageFilter.GaussianBlur(6)).save(OUT / f"blur_{i:03d}.jpg", quality=88)

    total = len(list(OUT.glob("*.jpg")))
    print(f"测试集已生成：{total} 张 -> {OUT}")


if __name__ == "__main__":
    main()
