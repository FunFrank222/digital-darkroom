# 模型目录

这里保存人脸检测模型及其可复现信息。

## YuNet 2026may

- 文件：`face_detection_yunet_2026may.onnx`
- 来源：OpenCV Zoo 官方仓库 `models/face_detection_yunet`
- 下载地址：`https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2026may.onnx`
- 大小：229738 字节
- SHA256：`EBAFCE4E3C118D6554634BE5C27AB333B4C047A9A8C3FAF1D7CF93101C22F0F0`
- 许可证：MIT License（随 OpenCV Zoo 模型目录发布）
- 用途：OpenCV 5.x `FaceDetectorYN` 人脸检测。

Windows 下部分 OpenCV 构建无法从含中文的路径加载 ONNX。本项目运行时会把模型复制到系统临时目录中的 ASCII 路径，再交给 OpenCV；仓库中的模型仍是唯一来源文件。

