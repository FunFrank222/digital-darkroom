# 集你太美 · 数字信号与图像处理修图软件

本仓库用于课程小组作业“修图软件”的开发与版本管理。推荐实现为 Python 桌面应用：使用 PySide6 搭建界面框架，使用 OpenCV 和 NumPy 实现图像算法，使用 Pillow 完成中文文字绘制。

当前阶段已完成：

- 阅读任务书与报告模板
- 将硬性要求拆成开发功能、算法方案与验收项
- 建立 Git 版本基线
- 建立 PySide6 应用骨架、暗房主题和左右工作面板
- 实现图片打开、拖放、缩放、平移和适应窗口
- 建立 Unicode 路径安全读图、统一异常处理和基础自动测试
- 实现非破坏式亮度、曝光、对比度和饱和度实时预览
- 实现拖框裁剪、左右旋转、撤销重做、编辑历史和另存为
- 实现光感、交互曲线、HSL 分色、色温、色调和直方图均衡化
- 实现锐化、高斯/双边平滑、任意角度旋转和中文文字叠加
- 增加实时 RGB 直方图、按住查看原图和提交结果缓存
- 实现暗通道先验去雾与透射率细化
- 实现文字或透明 PNG 可见水印、九宫格定位与重复平铺
- 集成 OpenCV YuNet 人脸检测，并提供不导出的检测框预览
- 实现羽化人脸蒙版美颜，框外像素保持不变
- 去雾、人脸检测和美颜预览使用后台线程，并丢弃过期结果
- 完成 39 项自动测试、定量实验、课程报告初稿和 Windows 可执行程序打包

详细方案见 [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md)。

## 建议目录结构

```text
photo-editor/
├─ app.py                    # 程序入口
├─ requirements.txt          # Python 依赖
├─ src/
│  ├─ ui/                    # PySide6 主窗口、工具面板、画布
│  ├─ core/                  # 图像文档、操作历史、渲染管线
│  ├─ operations/            # 基础图像处理算法
│  ├─ advanced/              # 去雾、水印、人脸检测和美颜
│  └─ utils/                 # 色彩空间、文件、性能辅助函数
├─ assets/                   # 图标、字体说明、模型说明
├─ models/                   # 人脸检测模型（大文件不建议直接提交）
├─ tests/                    # 单元测试与回归图像测试
├─ test_images/              # 自建或获授权的测试图片
└─ docs/                     # 报告素材、截图与实验数据
```

## Git 使用约定

- `main`：始终保持可运行、可演示。
- 每个功能使用独立分支，例如 `feature/crop`、`feature/dehaze`。
- 每完成一个可验证的小功能就提交一次，不把多个无关功能塞进一个提交。
- 建议提交格式：`feat: 增加裁剪工具`、`fix: 修正曝光溢出`、`test: 增加去雾对比测试`、`docs: 补充实验结果`。
- 演示稳定版本打标签，例如 `v0.1-mvp`、`v0.9-demo`、`v1.0-final`。

常用回退命令：

```bash
git log --oneline
git switch --detach <commit-id>     # 临时查看旧版本
git switch main                     # 返回主分支
git revert <commit-id>              # 用新提交安全撤销某次提交
git restore --source=<commit-id> -- <file>  # 恢复某个文件
```

## 本地运行

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe app.py
```

运行测试：

```powershell
.\.venv\Scripts\python.exe -m pytest
```

重新生成报告实验图与报告：

```powershell
.\.venv\Scripts\python.exe scripts\generate_report_assets.py
.\.venv\Scripts\python.exe scripts\build_report.py
```

构建 Windows 可执行程序：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
```

构建结果位于 `dist\DigitalDarkroom\DigitalDarkroom.exe`。课程报告初稿位于
`docs\数字暗房课程设计报告初稿.docx`；提交前请填写封面的班级、姓名和学号，
并按每位成员的真实分工修改个人贡献说明。

## 当前可用操作

- 文件：打开、拖放导入、另存为、未导出修改提醒。
- 构图：拖框裁剪、左右旋转 90°、任意角度旋转。
- 光线：亮度、曝光、对比度、光感和交互式曲线。「编辑 → 曲线调整」可直达光线面板里的曲线图。
- 颜色：饱和度、色温、绿—洋红色调、八色域 HSL 调节。
- 细节：锐化、高斯/双边平滑、全局均衡化和 CLAHE。
- 文字：中文内容、字号、颜色、透明度、描边和位置。
- 历史：撤销、重做、查看操作名称。Ctrl+Z 优先撤销当前工具的预览调整，再回退已应用的编辑。
- 画布：适应窗口、滚轮缩放、鼠标平移、原图对比。
- 仪表：随预览实时更新的 RGB/灰度直方图。
- 高级：暗通道去雾、文字/PNG 水印、人脸检测和仅人脸美颜。

## 人脸模型

仓库包含 OpenCV Zoo 的 YuNet 2026may 模型，来源、MIT 许可证和 SHA256 记录在 [models/README.md](models/README.md)。程序会处理 Windows 中文路径兼容问题；模型缺失或损坏时会给出明确提示。
