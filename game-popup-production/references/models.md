# 模型与 API

先根据请求选择实际需要的路线。在 Skill 文件夹执行 `python scripts/popup_api.py check sunburst layers`。它列出显示名对应的实际模型 ID、调用地址、必需环境变量及缺项，不联网，也不打印密钥。拿到成稿做动效只需 `check motion`。已接入同等能力的宿主，可由宿主在服务端执行同一阶段的真实命令并保存回执。

## 对照表

| 使用场景／命令路线 | 模型或服务 | 如何调用和取回 |
|---|---|---|
| 看图、盘点、标注、核对文字及位置 · `vision` | 当前会话可看图的助手；宿主可配置的示例是 GPT-6.1 Sol | 读真实参考图与实际素材，返回对象名、遮挡、像素框、文字和疑点。宿主没有看图能力时，先配置 `vision-api` |
| 外部视觉分析 · `vision-api` | 用户选择的多模态模型，实际 ID 由 `POPUP_VISION_MODEL` 提供 | 兼容 Chat Completions 的完整 URL，Bearer；`messages[].content` 传说明及 `image_url`，读取回答正文。返回的位置仍需叠图核对 |
| 复杂静态方案 · `sunburst`；简单方案 · `flare` | AIHubMix 通道的 GPT Image 2.5 Sunburst / Flare，上游 ID 分别为 `gpt-image-2.5-sunburst`、`gpt-image-2.5-flare` | POST `/ai/v1/images/generations`，Bearer；`model, prompt, size, n:1, output_format:"png", async:true, extra.quality`，参考放 `images[]` 的 data URL。保存返回的 `id`，GET `/ai/v1/images/{id}`，完成后读 `output[]` 的文件 |
| 透明重建、艺术字、横幅、图标、X · `layers`／`title` | Seedream 5.5，已使用的方舟型号 `doubao-seedream-5-5-261028` | POST `/api/v3/images/generations`，Bearer；`background:"transparent", output_format:"png", response_format:"b64_json"`，参考放 `image`，读 `data[0].b64_json`。检查实际 Alpha |
| 已指定 Seedream 的整体方案，或缺少游戏大厅 · `static-seed`／`lobby` | 同一 Seedream 5.5 | 同一端点，`background:"opaque"`。作为大厅的图单独生成，并留一份无弹窗底图 |
| 手脚、持物关系、局部结构 · `repair` | AIHubMix 的 Nano Banana 2.1，`gemini-nano-banana-2.1` | POST `/gemini/v1beta/models/{model}:streamGenerateContent`，`x-goog-api-key`。原图第一，补充参考居中，等尺寸黑白蒙版最后。读取 JSON、流式 JSON 或 SSE 中的实际图像 part |
| 返修后的主体重新去底 · `cutout` | 火山视觉智能主体分割，`saliency_seg` | 官方 SDK 签名调用 `CVProcess`，版本 `2022-08-31`，服务 `cv`，区域 `cn-north-1`。用返回图的 Alpha 乘回输入 Alpha，保留输入 RGB |
| 引擎物件动效／输入事件／切图／视频封装 | 本地计算 | 使用语义图层、锚点与透明材质；可调用本地 DCC、Unity、浏览器或 FFmpeg |
| 明确要 AI 氛围或主体视频素材 · `video` | Seedance 2.5，方舟型号 `doubao-seedance-2-5-260628` | POST `/api/v3/contents/generations/tasks`，正文 `content` 给文字与首帧，示例 5 秒、480p、无音频。保存任务 ID，GET 同一任务，成功后从 `content.video_url` 获取视频。需要原生样片时显式传 `--draft` |

以上 ID 是明确的供应商通道配置。接入点别名、地域和账号开通情况会变化；用户有自己的模型 Endpoint 时填账号实际值。GPT Image 和 Nano 在表内使用 AIHubMix 对应协议。更换供应商先核对该家的端点、鉴权、图片传法、透明与回包；同名模型不代表相同请求体。

例如用户明确选择已开通的 GPT Image 2.6 Sunburst 时，可将同协议的 `POPUP_SUNBURST_MODEL` 配为 `gpt-image-2.6-sunburst`。用户指定全程用 Seedream 时，整体方案也从 `static-seed` 开始；某个局部编辑模式与指定服务不匹配时，先说明差异，让用户决定是否启用其他模型。

## 缺模型时如何配置

**先选服务，再填当地凭据，重跑离线检查。** 本次只要求相关路线所列的键；现成素材的本地部分可以继续。配置中不要提交私钥、真实参考图或含鉴权的 URL 到 GitHub。

| 服务 | 设置在运行助手或脚本的环境中 |
|---|---|
| AIHubMix | `AIHUBMIX_API_KEY`，账号开通所选模型；GPT 图像还需异步图像任务权限。自定义同协议地址可用 `POPUP_HUB_ORIGIN`、`POPUP_NANO_BASE` |
| 方舟图片或视频 | `ARK_API_KEY`，也可分别用 `SEEDREAM_API_KEY`、`SEEDANCE_API_KEY`。示例域为北京地域。其他受支持地域或网关用 `POPUP_ARK_BASE`（含 `/api/v3`）；旧环境的完整 `SEEDREAM_API_URL` 也可用 |
| 火山视觉主体分割 | 开通主体分割，配置 `VOLC_ACCESSKEY` 与 `VOLC_SECRETKEY`，本地安装 `python -m pip install volcengine`；这项服务使用 AK/SK 签名 |
| 独立视觉助手 | `POPUP_VISION_URL` 完整聊天端点、`POPUP_VISION_MODEL`、`POPUP_VISION_KEY`；现有会话能直接看图时使用 `vision` 即可 |
| 可选模型别名 | `POPUP_SUNBURST_MODEL`、`POPUP_FLARE_MODEL`、`POPUP_SEEDREAM_MODEL`、`POPUP_NANO_MODEL`、`POPUP_SEEDANCE_MODEL` 各对应一项，不会隐式改到另一家 |

PowerShell 示例将密钥设在当前终端，可从该终端运行脚本。macOS 或 Linux 可用终端密钥管理器设置同名环境变量。已经运行的 GUI 助手需在可读到新变量的环境中重新打开。

```powershell
$secure = Read-Host '输入方舟 API Key' -AsSecureString
$env:ARK_API_KEY = [Net.NetworkCredential]::new('', $secure).Password
python scripts/popup_api.py check layers title lobby
```

[方舟图片 API](https://docs.volcengine.com/docs/ark/image-generation-api?lang=zh) · [方舟视频 API](https://console.volcengine.com/ark/region%3Acn-beijing/docs/create-video-generation-task-api) · [火山视觉及开通](https://console.volcengine.com/ai/console/info) · [官方签名 SDK 调用示例](https://github.com/volcengine/volc-sdk-python/blob/main/volcengine/example/visual/cv_process.py) · [AIHubMix 异步任务](https://docs.aihubmix.com/cn/api/async-tasks) · [Sunburst 请求结构](https://api.inferera.com/call/schema/models/gpt-image-2.5-sunburst/endpoints)

## 在没有宿主工具的环境运行

需要 Python 3.10+ 和 Pillow。以下路径是用户自己的文件；从 Skill 文件夹执行。把本次任务的完整设计提示写入 UTF-8 的 `prompt.txt`。

```bash
python scripts/popup_api.py check layers
python scripts/popup_api.py plan layers --prompt-file prompt.txt --ref approved.png --size 2048x1152
python scripts/popup_api.py run layers --prompt-file prompt.txt --ref approved.png --size 2048x1152 --job work/left-wing
python scripts/popup_api.py run repair --prompt-file fix.txt --ref character.png --mask hands.png --ratio 1:1 --image-size 2K --job work/hands
python scripts/popup_api.py run cutout --ref work/hands/edited.png --job work/character-alpha
python scripts/popup_api.py resume work/left-wing
```

`plan` 核对实际输入与调用摘要；`run` 会向对应供应商发送一次真实请求。每个独立素材用唯一工作目录；同一目录只创建一次。返回任务 ID 的路线用 `resume` 只读查询或取件；返回体已落盘的同步调用优先本地解析。遇到超时且没有 ID 或原始回包，先凭供应商请求号、时间或控制台核对。认证失败则回到配置步骤。透明性、图像解码、几何或视觉验收失败，应保留原件并明确需要哪种返修。

火山原生自动拆层也是可选入口。如果已接入该能力且需要快速候选层，可在同一方舟图片 API 使用 `layer_decomposition:true`、`layer_decomposition_options.text_recognition:true`、`size:"auto"`、`output_format:"png"`、`response_format:"url"`，读取实际层的 `z_index`、边界和图像。严格的物件独立性仍逐件验收，需要补全的件再走 `layers`。此模式与逐件透明重建分别记账。
