"""Offline route registry. No request or credential lookup happens at import time."""

import os
from dataclasses import dataclass
from urllib.parse import quote, urlsplit


@dataclass(frozen=True)
class Route:
    protocol: str
    model: str
    override: str = ""
    background: str = ""


ROUTES = {
    "sunburst": Route("hub", "gpt-image-2.5-sunburst", "POPUP_SUNBURST_MODEL"),
    "flare": Route("hub", "gpt-image-2.5-flare", "POPUP_FLARE_MODEL"),
    "static-seed": Route(
        "ark-image", "doubao-seedream-5-5-261028", "POPUP_SEEDREAM_MODEL", "opaque"
    ),
    "layers": Route(
        "ark-image", "doubao-seedream-5-5-261028", "POPUP_SEEDREAM_MODEL", "transparent"
    ),
    "title": Route(
        "ark-image", "doubao-seedream-5-5-261028", "POPUP_SEEDREAM_MODEL", "transparent"
    ),
    "lobby": Route(
        "ark-image", "doubao-seedream-5-5-261028", "POPUP_SEEDREAM_MODEL", "opaque"
    ),
    "repair": Route("nano", "gemini-nano-banana-2.1", "POPUP_NANO_MODEL"),
    "cutout": Route("cv", "saliency_seg"),
    "video": Route("ark-video", "doubao-seedance-2-5-260628", "POPUP_SEEDANCE_MODEL"),
    "vision": Route("host", "当前可看图助手"),
    "vision-api": Route("vision-api", "", "POPUP_VISION_MODEL"),
    **{
        name: Route("local", "本地，无生成模型")
        for name in ("layout", "material", "motion", "engine", "export", "live")
    },
}
REQUIRED = {
    "hub": [("AIHUBMIX_API_KEY",)],
    "nano": [("AIHUBMIX_API_KEY",)],
    "ark-image": [("SEEDREAM_API_KEY", "ARK_API_KEY")],
    "ark-video": [("SEEDANCE_API_KEY", "ARK_API_KEY")],
    "cv": [("VOLC_ACCESSKEY",), ("VOLC_SECRETKEY",)],
    "vision-api": [
        ("POPUP_VISION_URL",),
        ("POPUP_VISION_MODEL",),
        ("POPUP_VISION_KEY",),
    ],
}


def setting(*names):
    return next(
        (os.environ[n].strip() for n in names if os.environ.get(n, "").strip()), ""
    )


def https_url(value, allow_loopback=False):
    parts = urlsplit(value)
    is_local = (
        allow_loopback
        and parts.scheme == "http"
        and parts.hostname in ("127.0.0.1", "::1", "localhost")
    )
    if (
        (parts.scheme != "https" and not is_local)
        or not parts.hostname
        or parts.username
        or parts.password
        or parts.fragment
    ):
        raise ValueError("请配置 HTTPS 地址，凭据放在环境变量中。")
    return value


def config(stage):
    spec = ROUTES[stage]
    model = (setting(spec.override) if spec.override else "") or spec.model
    protocol = spec.protocol
    origin = (setting("POPUP_HUB_ORIGIN") or "https://aihubmix.com").rstrip("/")
    ark = (
        setting("POPUP_ARK_BASE") or "https://ark.cn-beijing.volces.com/api/v3"
    ).rstrip("/")
    if protocol == "hub":
        url = origin + "/ai/v1/images/generations"
    elif protocol == "nano":
        base = (setting("POPUP_NANO_BASE") or origin + "/gemini").rstrip("/")
        url = (
            base + "/v1beta/models/" + quote(model, safe="") + ":streamGenerateContent"
        )
    elif protocol == "ark-image":
        url = setting("SEEDREAM_API_URL") or ark + "/images/generations"
    elif protocol == "ark-video":
        url = ark + "/contents/generations/tasks"
    elif protocol == "cv":
        url = "https://visual.volcengineapi.com/?Action=CVProcess&Version=2022-08-31"
    elif protocol == "vision-api":
        url = setting("POPUP_VISION_URL")
    else:
        url = ""
    if url:
        https_url(url, allow_loopback=True)
        if protocol != "cv" and urlsplit(url).query:
            raise ValueError("服务地址应为普通 API 端点，密钥放在请求头。")
    missing = [
        " / ".join(group) for group in REQUIRED.get(protocol, []) if not setting(*group)
    ]
    return {
        "stage": stage,
        "protocol": protocol,
        "model": model,
        "url": url,
        "background": spec.background,
        "missing": missing,
    }


def auth(info):
    p = info["protocol"]
    if p == "nano":
        return {"x-goog-api-key": setting("AIHUBMIX_API_KEY")}
    keys = REQUIRED.get(p, [])
    if p == "vision-api":
        return {"Authorization": "Bearer " + setting("POPUP_VISION_KEY")}
    return (
        {"Authorization": "Bearer " + setting(*keys[0])} if keys and p != "cv" else {}
    )
