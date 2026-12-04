# 游戏弹窗全流程制作 · Game Popup Production

把角色素材、完整弹窗 PNG 或已确认的 PSD 做成可在大厅触发、可关闭、可跳转的游戏活动弹窗。从哪一步开始，由手头已有的成果决定。

[制作流程图](#制作流程) · [案例定稿与拆层](#星穹圣临案例) · [待机动效](#待机动效) · [安装](#安装)

## 制作流程

![从活动与静态方案、分层标注、透明素材、材质复位，到物件动效和引擎验收。局部返修及 AI 视频为按需分支。](examples/popup-workflow.png)

[查看完整十步流程](game-popup-production/SKILL.md) · [查看模型、API 与调用示例](game-popup-production/references/models.md)

<details>
<summary>按已有素材选择起点</summary>

| 已有内容 | 可以制作什么 |
|---|---|
| 活动文案和角色立绘 | 完整静态方案、大厅背景和独立 UI 素材 |
| 一张确认稿 | 有物件标注的拆层方案、透明材质、分层 PSD 和游戏切图 |
| PSD 或透明切图 | 按支点驱动的物件动效、入退场、Unity 或本地网页交互 |
| 已有成片 | 完整交互视频、独立待机循环或配对的 iPhone 实况照片 |

</details>

## 星穹圣临案例

**弹窗定稿。** 在游戏大厅中对照角色、标题、招募按钮和右上角关闭键的最终位置。

![星穹圣临活动弹窗定稿，左侧神女托起星芒，右侧为主标题和副标题，底部为招募按钮。](examples/stellar-final.webp)

**代表图层。** 从同一份定稿选出 9 个部件。棋盘底便于观察透明外缘，各格独立缩放以便看清细节。

![星穹圣临的九个独立部件：角色本体、左上羽翼、掌心星芒、绕身星轨、星仪、主艺术字、副标题横幅、招募按钮和关闭键。](examples/stellar-layers.webp)

### 待机动效

羽翼绕翼根展开，星芒从掌心沿金轨飞向星仪，随后招募按钮的金边亮起。下图是加强版的 **8 秒原速循环**。

![星穹圣临待机动效，羽翼、星轨、星仪和按钮按先后响应，人物面部保持稳定。](examples/stellar-idle.gif)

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
