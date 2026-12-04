"""Run one production request, then resume only that same job. Python 3.10+."""

import argparse
import base64
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from urllib import error, request
from urllib.parse import urljoin, urlsplit

from routes import ROUTES, auth, config, https_url, setting


def atomic(path, data):
    fd, temp = tempfile.mkstemp(prefix="." + path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def save(job, receipt):
    atomic(
        job / "job.json",
        json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf8"),
    )


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def send(method, url, headers, body=None):
    https_url(url, allow_loopback=True)
    data = (
        json.dumps(body, ensure_ascii=False).encode("utf8")
        if body is not None
        else None
    )
    req = request.Request(
        url,
        data=data,
        method=method,
        headers={
            **headers,
            **({"Content-Type": "application/json"} if data is not None else {}),
        },
    )
    with request.build_opener(NoRedirect).open(req, timeout=300) as response:
        result = response.read(256 * 1024 * 1024 + 1)
        if len(result) > 256 * 1024 * 1024:
            raise ValueError("返回文件过大，先核对原始请求。")
        request_id = response.headers.get("x-request-id") or response.headers.get(
            "x-tt-logid"
        )
        return result, request_id


def cv_client():
    from volcengine.visual.VisualService import VisualService

    client = VisualService()
    client.set_ak(setting("VOLC_ACCESSKEY"))
    client.set_sk(setting("VOLC_SECRETKEY"))
    client.set_scheme("https")
    return client


def image_from(data):
    from PIL import Image

    image = Image.open(io.BytesIO(data))
    image.load()
    return image


def decode64(value):
    return base64.b64decode("".join(value.split()), validate=True)


def native_image(raw):
    text = raw.decode("utf-8-sig")
    try:
        parsed = json.loads(text)
        chunks = parsed if isinstance(parsed, list) else [parsed]
    except json.JSONDecodeError:
        chunks = []
        records = [r for r in re.split(r"\r?\n\r?\n", text) if r.strip()]
        for index, record in enumerate(records):
            message = "\n".join(
                line[5:].lstrip()
                for line in record.splitlines()
                if line.startswith("data:")
            )
            if message.strip() and message.strip() != "[DONE]":
                try:
                    chunks.append(json.loads(message))
                except json.JSONDecodeError:
                    if index != len(records) - 1 or not chunks:
                        raise
    for chunk in chunks:
        if chunk.get("error") or (chunk.get("promptFeedback") or {}).get("blockReason"):
            raise ValueError("提供方返回拒绝或错误，已保存原回包。")
        if any(
            c.get("finishReason")
            in ("SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "RECITATION")
            for c in chunk.get("candidates", [])
        ):
            raise ValueError("提供方未交付可用图片。")
    for chunk in reversed(chunks):
        for candidate in chunk.get("candidates", []):
            finish = str(candidate.get("finishReason", "")).upper()
            if finish and finish not in ("STOP", "FINISH_REASON_UNSPECIFIED"):
                raise ValueError("模型未正常完成图片。")
            for part in reversed((candidate.get("content") or {}).get("parts", [])):
                item = part.get("inlineData") or part.get("inline_data") or {}
                if (
                    not part.get("thought")
                    and item.get("data")
                    and str(item.get("mimeType", item.get("mime_type", ""))).startswith(
                        "image/"
                    )
                ):
                    data = decode64(item["data"])
                    image_from(data)
                    return data
    raise ValueError("没有找到可解码的最终图片，已保留回包。")


def write_png(path, image):
    stream = io.BytesIO()
    image.save(stream, "PNG")
    atomic(path, stream.getvalue())


def finish_file(job, rec, name, status="ready"):
    rec.update(
        status=status,
        file=name,
        sha256=hashlib.sha256((job / name).read_bytes()).hexdigest(),
    )
    save(job, rec)


def store_image(job, rec, data):
    from PIL import ImageChops

    im = image_from(data)
    rec["actual_size"] = list(im.size)
    if rec["background"] == "transparent":
        if im.format != "PNG" or not (
            "A" in im.getbands() or "transparency" in im.info
        ):
            atomic(job / "received-image.bin", data)
            raise ValueError("该层未返回原生透明 PNG；实际文件和回包已保存。")
        low, high = im.convert("RGBA").getchannel("A").getextrema()
        if low != 0 or high == 0:
            atomic(job / "received-image.png", data)
            raise ValueError("该层缺少全透明外缘或可见主体，需要复核。")
    if rec["protocol"] == "cv":
        source = image_from((job / "target.png").read_bytes()).convert("RGBA")
        if im.size != source.size or "A" not in im.getbands():
            raise ValueError("分割结果尺寸或 Alpha 有误。")
        alpha = ImageChops.multiply(source.getchannel("A"), im.getchannel("A"))
        if alpha.getextrema()[0] != 0 or alpha.getextrema()[1] == 0:
            raise ValueError("分割结果没有有效前景与透明区。")
        source.putalpha(alpha)
        im = source
    if rec["protocol"] == "nano":
        from PIL import Image

        write_png(job / "candidate.png", im)
        src = image_from((job / "target.png").read_bytes()).convert("RGBA")
        mask = image_from((job / "mask.png").read_bytes()).convert("L")
        if im.size != src.size:
            finish_file(job, rec, "candidate.png", "needs_alignment")
            return
        im = Image.composite(im.convert("RGBA"), src, mask)
    name = "edited.png" if rec["protocol"] == "nano" else "result.png"
    write_png(job / name, im)
    finish_file(job, rec, name)


def query_url(rec):
    base = (
        rec["url"].rsplit("/", 1)[0]
        if rec["protocol"] == "hub"
        else rec["url"].rstrip("/")
    )
    return base + "/" + rec["task_id"]


def bound_config(rec):
    info = config(rec["stage"])
    if info["url"] != rec["url"] or info["model"] != rec["model"] or info["missing"]:
        raise ValueError("请先恢复原任务的供应商端点、模型和凭据。")
    return info


def recover(job, rec):
    p = rec["protocol"]
    raw = (job / "response.bin").read_bytes()
    if p == "nano":
        store_image(job, rec, native_image(raw))
        return
    data = json.loads(raw)
    if p == "vision-api":
        message = data["choices"][0]["message"]["content"]
        if not isinstance(message, str) or not message.strip():
            raise ValueError("视觉模型未返回可读分析。")
        atomic(job / "analysis.txt", message.encode("utf8"))
        finish_file(job, rec, "analysis.txt")
        return
    if p == "ark-image":
        store_image(job, rec, decode64(data["data"][0]["b64_json"]))
        return
    if p == "cv":
        if (
            data.get("code") != 10000
            or data.get("data", {}).get("algorithm_base_resp", {}).get("status_code", 0)
            != 0
        ):
            raise ValueError("主体分割未成功，核对开通状态与原回执。")
        store_image(job, rec, decode64(data["data"]["binary_data_base64"][0]))
        return
    task = data.get("id")
    if not isinstance(task, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,180}", task):
        raise ValueError("回包缺少有效任务 ID，请先核对原请求。")
    if (
        rec.get("task_id")
        and rec["task_id"] != task
        or data.get("model")
        and data["model"] != rec["model"]
    ):
        raise ValueError("任务或模型与原回执不符。")
    rec["task_id"] = task
    status = data.get("status", "pending")
    rec["status"] = "pending"
    save(job, rec)
    if status in ("failed", "cancelled", "canceled", "expired"):
        rec.update(status="failed")
        save(job, rec)
        return
    if status not in ("completed", "succeeded"):
        return
    if p == "hub":
        files = [
            item
            for item in data.get("output", [])
            if isinstance(item, dict) and item.get("type") == "file"
        ]
        if len(files) != 1:
            raise ValueError("已完成的任务未返回预期的一个文件。")
        item = files[0]
        if item.get("b64_json"):
            blob = decode64(item["b64_json"])
        else:
            loc = urljoin(rec["url"], item["content_url"])
            base = urlsplit(query_url(rec))
            dest = urlsplit(https_url(loc, allow_loopback=True))
            # Only authenticate downloads inside this task on the configured gateway.
            if (
                dest.netloc != base.netloc
                or not dest.path.startswith(base.path + "/content/")
                or any(s in (".", "..") for s in dest.path.split("/"))
            ):
                raise ValueError("下载地址与原任务不符，请通过供应商工具取件。")
            blob, _ = send("GET", loc, auth(bound_config(rec)))
        store_image(job, rec, blob)
    else:
        loc = data["content"]["video_url"]
        blob, _ = send("GET", https_url(loc), {})
        if len(blob) < 12 or blob[4:8] != b"ftyp":
            raise ValueError("收到的文件不是可识别的 MP4，核对原任务下载地址。")
        atomic(job / "result.mp4", blob)
        finish_file(job, rec, "result.mp4")


def run_job(args, info):
    from requests_for_popup import prepare, read_image

    if info["missing"]:
        raise ValueError("请先配置 " + "；".join(info["missing"]))
    payload = prepare(info, args)
    if info["protocol"] == "cv":
        client = cv_client()
    job = Path(args.job)
    try:
        job.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        raise ValueError("工作目录已存在，请先用 resume 核对原任务。") from None
    prompt_hash = (
        hashlib.sha256(Path(args.prompt_file).read_bytes()).hexdigest()
        if args.prompt_file
        else None
    )
    parameters = {
        k: payload[k]
        for k in (
            "size",
            "resolution",
            "duration",
            "ratio",
            "draft",
            "background",
            "output_format",
            "extra",
            "generationConfig",
        )
        if k in payload
    }
    rec = {
        **info,
        "status": "prepared",
        "prompt_sha256": prompt_hash,
        "parameters": parameters,
        "request_sha256": hashlib.sha256(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
        ).hexdigest(),
        "inputs": [
            {
                "name": Path(s).name,
                "sha256": hashlib.sha256(Path(s).read_bytes()).hexdigest(),
            }
            for s in args.ref + ([args.mask] if args.mask else [])
        ],
    }
    rec.pop("missing")
    if info["protocol"] in ("cv", "nano"):
        write_png(job / "target.png", read_image(args.ref[0])[2])
    if args.mask:
        write_png(job / "mask.png", read_image(args.mask)[2].convert("L"))
    rec["status"] = "submitted_unknown"
    save(job, rec)
    if info["protocol"] == "cv":
        reply = client.cv_process(payload)
        raw = (
            json.dumps(reply).encode()
            if isinstance(reply, dict)
            else (reply if isinstance(reply, bytes) else str(reply).encode())
        )
        reqid = reply.get("request_id") if isinstance(reply, dict) else None
    else:
        try:
            raw, reqid = send("POST", info["url"], auth(info), payload)
        except error.HTTPError as exc:
            rec["http_status"] = exc.code
            if 400 <= exc.code < 500 and exc.code not in (408, 499):
                rec["status"] = "rejected"
            save(job, rec)
            raise
    atomic(job / "response.bin", raw)
    if isinstance(reqid, str) and re.fullmatch(r"[\w.-]{1,128}", reqid):
        rec["request_id"] = reqid
    rec["status"] = "received"
    save(job, rec)
    recover(job, rec)
    return rec


def resume(job, wait):
    job = Path(job)
    rec = json.loads((job / "job.json").read_text("utf8"))
    if rec["status"] in ("ready", "needs_alignment"):
        f = job / rec["file"]
        if f.is_file() and hashlib.sha256(f.read_bytes()).hexdigest() == rec.get(
            "sha256"
        ):
            return rec
    if rec["status"] in ("rejected", "failed"):
        return rec
    if not (job / "response.bin").is_file():
        raise ValueError("提交结果未知且没有本地回包，请用时间和请求号核对供应商记录。")
    recover(job, rec)
    if rec["status"] != "pending":
        return rec
    info = bound_config(rec)
    deadline = time.monotonic() + max(0, wait)
    while True:
        raw, _ = send("GET", query_url(rec), auth(info))
        # Validate identity before replacing a known-good creation receipt.
        response = json.loads(raw)
        if response.get("id") != rec["task_id"] or (
            response.get("model") and response["model"] != rec["model"]
        ):
            raise ValueError("查询回执与已有任务不符。")
        atomic(job / "response.bin", raw)
        recover(job, rec)
        if rec["status"] != "pending" or time.monotonic() >= deadline:
            return rec
        time.sleep(min(3, max(0, deadline - time.monotonic())))


def main():
    ap = argparse.ArgumentParser(description="游戏弹窗模型配置与单任务调用")
    sub = ap.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check")
    check.add_argument("stages", nargs="+", choices=sorted(ROUTES))
    for command in ("plan", "run"):
        action = sub.add_parser(command)
        action.add_argument("stage", choices=sorted(ROUTES))
        action.add_argument("--prompt-file")
        action.add_argument("--ref", action="append", default=[])
        action.add_argument("--mask")
        action.add_argument("--size", default="2048x1152")
        action.add_argument(
            "--ratio", help="Nano 输出画幅，默认取最接近图 1 的受支持比例"
        )
        action.add_argument("--image-size", choices=("1K", "2K", "4K"), default="2K")
        action.add_argument("--duration", type=int, choices=range(4, 16), default=5)
        action.add_argument("--draft", action="store_true")
        if command == "run":
            action.add_argument("--job", required=True)
    r = sub.add_parser("resume")
    r.add_argument("job")
    r.add_argument("--wait", type=int, default=0, help="轮询原任务的最长秒数")
    args = ap.parse_args()
    if args.command == "check":
        rows = [config(s) for s in args.stages]
        for row in rows:
            row["status"] = (
                "needs_configuration"
                if row["missing"]
                else (
                    "host_capability_required"
                    if row["protocol"] == "host"
                    else "local"
                    if row["protocol"] == "local"
                    else "configured_not_verified"
                )
            )
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 2 if any(row["missing"] for row in rows) else 0
    if args.command == "resume":
        result = resume(args.job, args.wait)
    else:
        info = config(args.stage)
        if args.command == "plan":
            from requests_for_popup import prepare

            body = prepare(info, args)
            print(
                json.dumps(
                    {
                        **info,
                        "request_fields": list(body),
                        "references": len(args.ref),
                        "mask": bool(args.mask),
                        "network": False,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
        result = run_job(args, info)
    print(
        json.dumps(
            {
                k: result[k]
                for k in ("stage", "model", "status", "task_id", "file")
                if k in result
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if result["status"] in ("ready", "pending") else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except error.HTTPError as exc:
        sys.exit(f"HTTP {exc.code}。核对配置或原任务回执。")
    except (error.URLError, TimeoutError, ConnectionError):
        sys.exit("连接中断。已有工作目录请用 resume 核对，避免重复提交。")
    except (ValueError, OSError, ImportError, KeyError, IndexError, TypeError) as exc:
        if isinstance(exc, ImportError):
            sys.exit(
                "缺少 Python 依赖：" + str(exc.name) + "；请参阅模型或切图配置说明。"
            )
        if isinstance(exc, (KeyError, IndexError, TypeError)):
            sys.exit("未能解析输入或供应商回执，请核对已保存的工作目录。")
        sys.exit(str(exc))
    except Exception:
        sys.exit("供应商未返回可确认的结果，请保留工作目录并核对原请求。")
