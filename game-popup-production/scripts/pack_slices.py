"""Pack registered PNG layers into game sprites, a layout and an optional raster PSD."""

import argparse
import json
import math
import re
import tempfile
from pathlib import Path

from PIL import Image, ImageChops


def values(value, count, label, integer=False):
    if (
        not isinstance(value, list)
        or len(value) != count
        or any(
            type(n) not in (int, float)
            or not math.isfinite(n)
            or (integer and type(n) is not int)
            for n in value
        )
    ):
        raise ValueError("数值或维度不正确：" + label)
    return value


def composite(base, sprite, rect, opacity, blend):
    x, y, w, h = rect
    left = max(0, x)
    top = max(0, y)
    right = min(base.width, x + w)
    bottom = min(base.height, y + h)
    if right <= left or bottom <= top:
        return
    src = sprite.crop((left - x, top - y, right - x, bottom - y))
    if opacity != 255:
        src.putalpha(
            src.getchannel("A").point([round(a * opacity / 255) for a in range(256)])
        )
    dst = base.crop((left, top, right, bottom))
    if blend == "screen":
        overlay = ImageChops.screen(dst.convert("RGB"), src.convert("RGB"))
        color = Image.composite(overlay, src.convert("RGB"), dst.getchannel("A"))
        color.putalpha(src.getchannel("A"))
        src = color
    base.paste(Image.alpha_composite(dst, src), (left, top))


def pack(manifest, out, padding=2, psd=False):
    srcdir = manifest.resolve().parent
    project = json.loads(manifest.read_text("utf-8-sig"))
    W, H = values(project["canvas"], 2, "canvas", True)
    if not (
        0 < W <= 30000
        and 0 < H <= 30000
        and W * H <= 100_000_000
        and 0 <= padding <= 64
    ):
        raise ValueError("画布或留边超出支持范围。")
    if not isinstance(project.get("layers"), list) or not project["layers"]:
        raise ValueError("至少需要一个图层。")
    if out.exists():
        raise ValueError("目标目录已存在，请为本次交付选择新目录。")
    if psd:
        from psd_tools import PSDImage
        from psd_tools.constants import BlendMode

        document = PSDImage.new("RGBA", (W, H), (0, 0, 0, 0))
    out.parent.mkdir(parents=True, exist_ok=True)
    base = Image.new("RGBA", (W, H))
    rows = []
    seen = set()
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        folder = Path(temp) / "package"
        sprites = folder / "sprites"
        sprites.mkdir(parents=True)
        for z, row in enumerate(project["layers"]):
            ident = row["id"]
            if (
                not isinstance(ident, str)
                or not re.fullmatch("[a-z][a-z0-9_-]{0,79}", ident)
                or ident in seen
            ):
                raise ValueError("图层 ID 无效或重复。")
            seen.add(ident)
            source = (srcdir / row["file"]).resolve()
            if not source.is_relative_to(srcdir):
                raise ValueError("图层文件须位于输入清单目录内。")
            with Image.open(source) as im:
                if im.format != "PNG" or getattr(im, "n_frames", 1) != 1:
                    raise ValueError(ident + " 需要单帧 PNG。")
                if (
                    "A" not in im.getbands()
                    and "transparency" not in im.info
                    and not row.get("opaque")
                ):
                    raise ValueError(
                        ident + " 缺少 Alpha；完整不透明底图可声明 opaque。"
                    )
                image = im.convert("RGBA")
            x, y = values(row.get("at", [0, 0]), 2, "at", True)
            bbox = image.getchannel("A").getbbox()
            if not bbox:
                raise ValueError(ident + " 是空层。")
            blend = row.get("blend", "normal")
            opacity = row.get("opacity", 255)
            if (
                blend not in ("normal", "screen")
                or type(opacity) is not int
                or not 0 <= opacity <= 255
            ):
                raise ValueError(ident + " 的混合模式或不透明度不受支持。")
            if "nine_slice" in row:
                l, t, r, b = values(row["nine_slice"], 4, "nine_slice", True)
                if min(l, t, r, b) < 0 or l + r >= image.width or t + b >= image.height:
                    raise ValueError(ident + " 的九宫格边距没有留下有效中心。")
                tile = image
                left = x
                top = y
            else:
                a, b, c, d = bbox
                tile = Image.new("RGBA", (c - a + 2 * padding, d - b + 2 * padding))
                tile.paste(image.crop(bbox), (padding, padding))
                left = x + a - padding
                top = y + b - padding
            rect = [left, top, tile.width, tile.height]
            pivot = values(
                row.get(
                    "pivot", [x + (bbox[0] + bbox[2]) / 2, y + (bbox[1] + bbox[3]) / 2]
                ),
                2,
                "pivot",
            )
            hit = row.get("hit")
            if hit is not None:
                if min(values(hit, 4, "hit")[2:]) <= 0:
                    raise ValueError(ident + " 的命中框为空。")
            entry = {
                "id": ident,
                "name": row.get("name", ident),
                "file": "sprites/" + ident + ".png",
                "z": z,
                "rect": rect,
                "pivot_canvas": pivot,
                "pivot_unity": [
                    (pivot[0] - left) / tile.width,
                    1 - (pivot[1] - top) / tile.height,
                ],
                "blend": blend,
                "opacity": opacity,
            }
            for key in ("group", "role", "hit", "action", "nine_slice", "font"):
                if key in row:
                    entry[key] = row[key]
            tile.save(folder / entry["file"], "PNG")
            rows.append(entry)
            composite(base, tile, rect, opacity, blend)
            if psd:
                layer = document.create_pixel_layer(
                    tile,
                    name=ident,
                    left=left,
                    top=top,
                    opacity=opacity,
                    blend_mode=BlendMode.SCREEN
                    if blend == "screen"
                    else BlendMode.NORMAL,
                )
                # The setter writes the Unicode layer name and its legacy Pascal-string fallback.
                layer.name = entry["name"]
        base.save(folder / "preview.png")
        (folder / "layout.json").write_text(
            json.dumps(
                {
                    "canvas": [W, H],
                    "coordinates": "top-left-pixels",
                    "order": "back-to-front",
                    "layers": rows,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf8",
        )
        if psd:
            document.save(folder / "popup.psd")
            with (folder / "popup.psd").open("rb") as handle:
                reopened = PSDImage.open(handle)
                if len(reopened) != len(rows) or reopened.size != (W, H):
                    raise ValueError("PSD 图层数或画布验收失败。")
                for layer, entry in zip(reopened, rows):
                    if (
                        layer.name != entry["name"]
                        or [layer.left, layer.top, layer.width, layer.height]
                        != entry["rect"]
                    ):
                        raise ValueError("PSD 图层名、次序或位置验收失败。")
                    with Image.open(folder / entry["file"]) as sprite:
                        raw = layer.topil().convert("RGBA")
                        if ImageChops.difference(raw, sprite).getbbox(alpha_only=False):
                            raise ValueError(
                                "PSD 图层像素与 PNG 不一致：" + entry["id"]
                            )
        folder.rename(out)
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--padding", type=int, default=2)
    p.add_argument("--psd", action="store_true")
    args = p.parse_args()
    try:
        rows = pack(args.manifest, args.output, args.padding, args.psd)
        print(f"{len(rows)} 层 → {args.output}")
    except (OSError, ImportError, ValueError, KeyError, TypeError) as e:
        p.exit(2, str(e) + "\n")
