# 物件动效、引擎与视频

## 动作设计

给每件要动的物体写下「受什么力／支点／运动到哪里／光照到谁／在什么时刻停」。按物体结构分配动作，选一个主动作承载注意力，再安排光或次要物件响应。人物脸部、正文和按钮命中区应稳定。风格克制时，清晰的轮廓位移比不断闪烁更容易读懂。

- 羽翼绕翼根展开、回落，远端羽尖稍滞后；机甲按头颈、肩或腕轴来动。岩石、桌面、底座可作为静止参照。衣角或飘带两端有摆幅，中间文字区权重为零。
- 星芒先蓄亮，星核和有色拖尾沿原画曲线移动，到达球仪时才让环架和晶面响应，最后点亮招募边框。浅色羽面上的星核需要可辨轮廓。玻璃局部折光、金属沿棱扫光；各自使用蒙版。
- 需要加强动效时，同分辨率、同相位并排看新旧版。跟踪一个真实翼尖或关节在一轮内两个极值间的像素距离。人物保持刚性时，检查编码前多个甚至全部待机帧的五官样区。幅度和待机周期随作品决定。
- 本地优先用 Unity Transform、Animator、粒子、材质蒙版，或浏览器 Canvas/WebGL。用户明确需要 AI 视频素材时，按模型表调用 Seedance 2.5，使用冻结的独立图层作为首帧；若模型仅返回普通视频，为叠底准备独立 Alpha 蒙版、受控遮罩或合适的视频格式。先检验首尾、身份、文字、边缘。将整张截图平移或生成一段视频，不能承担引擎输入事件。

## 交互状态

| 状态 | 进入和离开 |
|---|---|
| 大厅 | 先显示真实大厅。收到本次活动触发，再显示模态遮罩与弹窗根节点 |
| 入场 | 遮罩渐暗，结构、主体、标题和 CTA 有先后。按产品约定在可操作后启用命中 |
| 待机 | 播放对象循环；悬停、按下、抬起、取消各有正确反馈。退场开始立即锁住本次操作 |
| 退场 | ×、Esc、系统返回和 CTA 共用退出过程，记录退出原因。CTA 的接收端可以不同。全组及遮罩收起后恢复大厅输入，只派发一次相应事件 |

Unity 交付时使用 Canvas、CanvasScaler、GraphicRaycaster、EventSystem，控件接 Button.onClick；装饰关闭 Raycast Target。安全区、锚点和九宫格写进预制体。给开发独立的活动根、Open 和关闭/行动回调。登录或大厅就绪事件触发 Open。测试快速双击、动画中关闭、遮罩后的控件、重开、横竖屏或目标机型；检查关掉后拦截层一起失效。演示回调写明目的地，真实业务导航由游戏方接线。

可直接复制 [GamePopupController.cs](../assets/unity/GamePopupController.cs) 到使用 UGUI 的工程。挂在常驻的活动宿主，指定子节点的 CanvasGroup 和关闭 Button。把招募、工坊等实际按钮填入 Actions，各自的 After Exit 接对应业务目的地。遮罩使用可接收射线的全屏 Graphic，每只按钮只由控制器绑定一次。大厅就绪事件调 Open，系统返回输入调 Cancel。在 On Enter、On Idle、On Exit 上触发本作品的 Animator 或特效。组件以未缩放时间淡入淡出，退出完毕后派发该次动作。

浏览器试玩要实际点击 X、主按钮和重新打开的入口，验证整组隐藏及后层响应。Unity 要求的提交在目标 Unity 编辑器或 Player 打开并操作；网页验证和引擎验证分别记录。拿不到目标引擎时，仍可交付已验证的开发切图、接入说明及网页试玩，标明待测部分。

## 输出选项

- **完整交互视频** 录下大厅、入场、待机、点击、退场与回到大厅；**待机循环**只含完整周期。最后一帧取在下个周期起点之前，另用周期边界帧对照首帧。用 FFmpeg 导出 H.264 / yuv420p，核对实际解码帧数、时长和界面文字。
- **iPhone 实况照片** 只在需要时交付。用定稿画面对应的视频帧作封面。JPEG Apple MakerNote tag 17 与 MOV 的 QuickTime content identifier 写入同一 UUID；MOV 包含 `mebx` 定时元数据轨，`com.apple.quicktime.still-image-time` 的样本时间与封面一致。使用支持该写法的本地配对工具或 Apple AVFoundation/PhotoKit。可以提供常规 3 秒精选与用户要保留的完整长度；由目标相册确认播放。验证同名 JPG/MOV、配对 ID、封面时刻和解码时长，再打包 ZIP 或原件归档 LIVP。真机、平台发布和文件级验证要分别说明。[Apple 对 Live Photo 资源的说明](https://developer.apple.com/documentation/avfoundation/avcapturephotosettings/livephotomoviemetadata)

Windows 或 Linux 可选用公开的 [LiveCanvas 跨平台配对脚本与依赖](https://github.com/pengchujin/livecanvas/tree/168e1461059105d091ba0df666703c63ccbaaa5c/livecanvas/scripts)。在本地工具目录运行 `python pair_live_photo.py cover.jpg idle.mp4 new-pair 1.5 30`，此例是 30 fps 无声 H.264、封面位于 1.5 秒。用 ExifTool 读回两文件 ID，用 ffprobe 核对数据轨在电影时间轴上的时间，并完整解码视频。
