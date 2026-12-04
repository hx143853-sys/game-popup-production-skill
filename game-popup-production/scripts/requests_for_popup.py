"""Prepare model-specific bodies from a prompt and actual local media."""

import base64
import io
import math
import re
from pathlib import Path
from PIL import Image, ImageOps

MIME = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
NANO_RATIOS = (
    "1:1",
    "2:3",
    "3:2",
    "4:3",
    "3:4",
    "16:9",
    "9:16",
    "21:9",
    "4:5",
    "5:4",
    "1:4",
    "4:1",
    "1:8",
    "8:1",
)


def read_image(path):
    raw = Path(path).read_bytes()
    with Image.open(io.BytesIO(raw)) as im:
        if im.format not in MIME or getattr(im, "n_frames", 1) != 1:
            raise ValueError("参考图需要单帧 PNG、JPEG 或 WebP。")
        mime = MIME[im.format]
        im.load()
        ref = ImageOps.exif_transpose(im)
        # PNG after orientation normalization keeps masks and pixel coordinates aligned.
        if ref.size != im.size or im.getexif().get(274, 1) != 1:
            out = io.BytesIO()
            ref.convert("RGBA").save(out, "PNG")
            raw, mime = out.getvalue(), "image/png"
        return raw, mime, ref.convert("RGBA")


def inline(data):
    raw, mime, _ = data
    return {"mimeType": mime, "data": base64.b64encode(raw).decode("ascii")}


def uri(data):
    part = inline(data)
    return "data:" + part["mimeType"] + ";base64," + part["data"]


def dimensions(size, protocol):
    if not re.fullmatch(r"[1-9][0-9]{1,4}x[1-9][0-9]{1,4}", size):
        raise ValueError("尺寸示例为 2048x1152。")
    w, h = map(int, size.split("x"))
    if protocol == "hub" and (
        w % 16
        or h % 16
        or max(w, h) > 3840
        or max(w, h) > 3 * min(w, h)
        or not 655360 <= w * h <= 8294400
    ):
        raise ValueError(
            "此图像通道需要 16 的倍数、长短边比不超过 3，面积与长边须处在模型支持范围。"
        )
    if protocol == "ark-image" and (
        max(w, h) > 16 * min(w, h) or not 921600 <= w * h <= 4624220
    ):
        raise ValueError("Seedream 5.5 可用 1024x1024 或 2048x1152 等受支持画布。")
    return w, h


def cv_input(image):
    raw, _, rgba = image
    if min(rgba.size) < 128 or max(rgba.size) > 4096:
        raise ValueError("主体分割输入的每边需要在 128 至 4096 像素之间。")
    if len(base64.b64encode(raw)) > 4_700_000:
        flat = Image.new("RGB", rgba.size, "white")
        flat.paste(rgba, mask=rgba.getchannel("A"))
        for quality in (95, 90, 85):
            buf = io.BytesIO()
            flat.save(buf, "JPEG", quality=quality, subsampling=0)
            raw = buf.getvalue()
            if len(base64.b64encode(raw)) <= 4_700_000:
                break
        else:
            raise ValueError("分割输入过大，请等比缩小输入、记录复位比例。")
    return {
        "req_key": "saliency_seg",
        "binary_data_base64": [base64.b64encode(raw).decode("ascii")],
        "only_mask": 3,
        "rgb": [-1, -1, -1],
        "refine_mask": 2,
        "return_url": False,
    }


def prepare(info, args):
    p = info["protocol"]
    refs = [read_image(x) for x in args.ref]
    if p in ("local", "host"):
        raise ValueError("本地或当前助手路线请由宿主直接执行。")
    if p == "cv":
        if len(refs) != 1 or args.mask:
            raise ValueError("分割需要一张已修好的主体图。")
        return cv_input(refs[0])
    if not args.prompt_file:
        raise ValueError("请用 --prompt-file 提供本次的 UTF-8 提示词。")
    prompt = Path(args.prompt_file).read_text(encoding="utf-8-sig").strip()
    if not prompt:
        raise ValueError("提示词为空。")
    if args.mask and p != "nano":
        raise ValueError("局部编辑蒙版用于 repair 路线。")
    if args.draft and p != "ark-video":
        raise ValueError("--draft 用于 Seedance 样片。")
    if p in ("ark-image", "hub"):
        dimensions(args.size, p)
        limit = 10 if p == "ark-image" else 16
        if len(refs) > limit or (info["stage"] == "layers" and not refs):
            raise ValueError("拆层需传定稿；参考图数需处在该通道支持范围。")
        if p == "ark-image":
            body = {
                "model": info["model"],
                "prompt": prompt,
                "size": args.size,
                "output_format": "png",
                "background": info["background"],
                "response_format": "b64_json",
                "watermark": False,
            }
            if refs:
                body["image"] = [uri(x) for x in refs]
        else:
            body = {
                "model": info["model"],
                "prompt": prompt,
                "size": args.size,
                "n": 1,
                "output_format": "png",
                "async": True,
                "extra": {"quality": "high"},
            }
            if refs:
                body["images"] = [uri(x) for x in refs]
        return body
    if p == "nano":
        if not 1 <= len(refs) <= 4 or not args.mask:
            raise ValueError("局部编辑需图 1 和等尺寸黑白蒙版，另可给至多 3 张参考。")
        mask = read_image(args.mask)
        if mask[2].size != refs[0][2].size:
            raise ValueError("选区蒙版必须与图 1 像素尺寸相同。")
        w, h = refs[0][2].size

        def ratio_error(ratio):
            a, b = map(int, ratio.split(":"))
            return abs(math.log((w / h) / (a / b)))

        ratio = args.ratio or min(NANO_RATIOS, key=ratio_error)
        if ratio not in NANO_RATIOS:
            raise ValueError("请选择 Nano 2.1 支持的画幅，必要时先等比留边。")
        mask_gray = mask[2].convert("L")
        if mask_gray.getextrema()[0] == mask_gray.getextrema()[1]:
            raise ValueError("蒙版须区分修改区域与保护区域。")
        buf = io.BytesIO()
        mask_gray.save(buf, "PNG")
        instructions = (
            "图1是待修原图，中间图只作参考；最后是等尺寸选区，白色改、黑色保留。保持图1构图。\n"
            + prompt
        )
        parts = [{"text": instructions}] + [{"inlineData": inline(x)} for x in refs]
        parts.append(
            {
                "inlineData": {
                    "mimeType": "image/png",
                    "data": base64.b64encode(buf.getvalue()).decode("ascii"),
                }
            }
        )
        if (
            sum(len(x["inlineData"]["data"]) for x in parts if "inlineData" in x)
            + len(instructions.encode())
            > 20_000_000 - 2048
        ):
            raise ValueError("局部编辑输入超出通道传输大小，请先裁出带上下文的选区。")
        return {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "candidateCount": 1,
                "responseModalities": ["TEXT", "IMAGE"],
                "imageConfig": {"aspectRatio": ratio, "imageSize": args.image_size},
            },
        }
    if p == "vision-api":
        if not refs:
            raise ValueError("看图分析需要至少一张真实参考图。")
        content = [{"type": "text", "text": prompt}] + [
            {"type": "image_url", "image_url": {"url": uri(x)}} for x in refs
        ]
        return {
            "model": info["model"],
            "messages": [{"role": "user", "content": content}],
        }
    if p == "ark-video":
        if len(refs) not in (1, 2):
            raise ValueError("视频素材需要一张首帧，首尾帧模式另给一张末帧。")
        content = [{"type": "text", "text": prompt}]
        for image, role in zip(refs, ("first_frame", "last_frame")):
            content.append(
                {"type": "image_url", "image_url": {"url": uri(image)}, "role": role}
            )
        return {
            "model": info["model"],
            "content": content,
            "duration": args.duration,
            "resolution": "480p",
            "ratio": "adaptive",
            "generate_audio": False,
            "watermark": False,
            **({"draft": True} if args.draft else {}),
        }
    raise ValueError("未知路线。")
