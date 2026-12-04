# 复位、PSD 与开发切图

## 从分层到可用素材

保留定稿与每件模型原件。通过真实轮廓、锚点和遮挡关系确定等比缩放与位置，先复位到定稿画布，再给开发导出裁边图。图表里的生成位置与游戏里的设计位置分别记录。给会翻动或位移的物件补全背面或被遮部分，保证动作极值时仍有足够纹理。

推荐把开发素材包、原生 PSD 和参考图分别放好。命名表达对象与用途，例如 `wing-left`、`title-plate`、`recruit-label`、`close`。图集需要的边缘扩展可在引擎打图集时做。保留 Alpha=1 的柔光、发丝与阴影边。按钮九宫格要有实测固定边宽，整幅插画按等比缩放。

## 可以直接运行的导出

输入为已经确认对齐的 PNG。完整画布层的 `at` 为 `[0,0]`；已裁过的素材用实际左上角。将清单和它引用的 PNG 放在同一输入目录树。以下为一个两件素材的局部示例，正式项目加入其余实际层。

```json
{
  "canvas": [1920, 1080],
  "layers": [
    {"id":"wing-left","name":"左翼","file":"art/wing.png","at":[160,130],"pivot":[600,410],"group":"popup","role":"wing"},
    {"id":"recruit","name":"招募按钮","file":"art/button.png","at":[1070,840],"pivot":[1260,890],"hit":[1060,833,400,111],"group":"popup","role":"button","action":"openRecruit"}
  ]
}
```

```bash
python -m pip install "Pillow>=10.3" "psd-tools>=1.17.2,<2"
python scripts/pack_slices.py path/to/layers.json path/to/new-delivery --padding 2 --psd
```

- 输出 `sprites/*.png`、`layout.json`、`preview.png`；指定 `--psd` 时生成真正可分别隐藏移动的像素层 `popup.psd` 并重新打开核对。已有 PSD 内的可编辑字、图层组、智能对象、蒙版和样式请保留原工程，另外交付。脚本从 PNG 组装的 PSD 中，艺术字仍是像素层。
- `rect` 的格式为 `[left,top,width,height]`，含透明留边，单位为原画布像素。图层顺序由后往前，`pivot_canvas` 的原点在画布左上；`pivot_unity` 以素材左下为原点归一化。枢轴落在图片外时，可用父节点承载该枢轴。引擎以不同屏幕比例显示时，按同一画布变换位置与命中区。
- `nine_slice` 的顺序为左、上、右、下，单位是源图像素。设置该字段时保留完整源图，以免裁边改变九宫格边距。Unity Sprite.border 的顺序是左、下、右、上，导入时转换。没有九宫格的素材按 Alpha 裁紧并加指定留边。
- `normal` 与 `screen`（滤色）均有复合预览。其他 Photoshop 混合模式应从原 PSD 保留或单独开发对应材质。重要发光既要看预览，也要在目标引擎与真实大厅叠底。
- 交给开发的交互清单写明每个按钮的命中区、禁用和按压状态、导航事件；需动态文本时附原文和允许使用的字体/回退来源。导入时使用 Sprite (2D and UI)、透明输入、适合当前压缩的纹理设置，在最终屏幕尺寸检查边缘与文字。
