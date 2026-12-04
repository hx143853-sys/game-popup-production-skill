"""Apply a painted material transmission map to a registered RGBA sprite."""

import argparse
from pathlib import Path
from PIL import Image, ImageChops


def apply_transmission(source, transmission, protect=None):
    if "A" not in source.getbands() and "transparency" not in source.info:
        raise ValueError("请先准备有真实透明外缘的素材。")
    if source.size != transmission.size or (
        protect is not None and source.size != protect.size
    ):
        raise ValueError("晶面、保护蒙版与素材必须对齐且尺寸相同。")
    result = source.convert("RGBA")
    strength = transmission.convert("L")
    if protect is not None:
        strength = ImageChops.multiply(
            strength, ImageChops.invert(protect.convert("L"))
        )
    result.putalpha(
        ImageChops.multiply(result.getchannel("A"), ImageChops.invert(strength))
    )
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sprite", type=Path)
    ap.add_argument(
        "transmission", type=Path, help="灰阶透光蒙版，0 保留原 Alpha，255 透光最强"
    )
    ap.add_argument("output", type=Path)
    ap.add_argument("--protect", type=Path, help="保护蒙版，白色保护金属、高光和文字")
    args = ap.parse_args()
    try:
        with Image.open(args.sprite) as source, Image.open(args.transmission) as mask:
            if args.protect:
                with Image.open(args.protect) as protected:
                    result = apply_transmission(source, mask, protected)
            else:
                result = apply_transmission(source, mask)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("xb") as stream:
            result.save(stream, "PNG")
    except (OSError, ValueError) as e:
        ap.exit(2, str(e) + "\n")
