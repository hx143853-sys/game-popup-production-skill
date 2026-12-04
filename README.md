# 游戏弹窗全流程制作 · Game Popup Production

把角色素材、完整弹窗 PNG 或已确认的 PSD 做成可在大厅触发、可关闭、可跳转的游戏活动弹窗。从哪一步开始，由手头已有的成果决定。

| 已有内容 | 可以制作什么 |
|---|---|
| 活动文案和角色立绘 | 完整静态方案、大厅背景和独立 UI 素材 |
| 一张确认稿 | 有物件标注的拆层方案、透明材质、分层 PSD 和游戏切图 |
| PSD 或透明切图 | 按支点驱动的物件动效、入退场、Unity 或本地网页交互 |
| 已有成片 | 完整交互视频、独立待机循环或配对的 iPhone 实况照片 |

## 安装

将本仓库中的整个 [game-popup-production](game-popup-production/) 文件夹复制到助手的 Skills 目录，保留其子目录。Codex 用户可放在用户目录下的 `.agents/skills/`；重新打开会话后，以 `$game-popup-production` 调用。[Codex Skills](https://developers.openai.com/codex/skills)

首次安装可先执行 `git clone --depth 1 https://github.com/hx143853-sys/game-popup-production-skill.git`。在 Windows PowerShell 运行以下命令。已有同名 Skill 时先对照版本，再决定更新。

```powershell
$skills = Join-Path $env:USERPROFILE '.agents/skills'
New-Item -ItemType Directory -Force -Path $skills | Out-Null
if (-not (Test-Path (Join-Path $skills 'game-popup-production'))) {
    Copy-Item -LiteralPath './game-popup-production-skill/game-popup-production' -Destination $skills -Recurse
}
```

## 开始使用

> 用 $game-popup-production 把这张活动图做成登录弹窗。人物、底框和大厅独立，点击「前往」走活动入口，右上角可关闭。先给我看分层标注。

> 我已经有确认过的分层 PSD。让羽翼绕翼根展开，人物五官稳定，输出可点击预览和干净的待机循环。

在 `game-popup-production` 文件夹运行离线配置检查，例如 `python scripts/popup_api.py check layers repair`。每一步标明模型、调用协议、需要的凭据和结果。缺少必需服务时先引导配置；已有素材的本地工作不要求额外的模型账户。

配置检查仅需 Python 3.10+。需要图片处理或导出 PSD 时，在自己的虚拟环境中执行 `python -m pip install -r requirements.txt`。主体分割的签名 SDK 按需安装，Unity 模板使用 UGUI。

新做整张弹窗，常用 GPT Image 2.5 Sunburst／Flare。透明切图、字标、按钮、X 和独立大厅用 Seedream 5.5。手脚与持物关系用 Nano Banana 2.1 局部编辑，修后主体用火山视觉分割。玻璃透光、图层复位、物件微动、Unity 交互和视频封装在本地完成；需要 AI 视频素材时才调用 Seedance 2.5。

- [完整流程](game-popup-production/SKILL.md)
- [模型、API 配置与调用示例](game-popup-production/references/models.md)
- [美术、拆层与半透明材质](game-popup-production/references/artwork.md)
- [切图坐标、PSD 与开发交付](game-popup-production/references/delivery.md)
- [物件动效、Unity 和实况照片](game-popup-production/references/motion.md)
