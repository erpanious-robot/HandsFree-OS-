# 本地模型

模型二进制不提交 Git。应用运行时不联网下载模型。

- 来源：Google MediaPipe 官方版本化下载地址，Face Landmarker float16 / version 1。
- 官方任务文档：https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker
- 官方文档链接的模型卡：https://huggingface.co/litert-community/MediaPipe-FaceLandmarker
- 模型卡标记 Apache-2.0；不得将网页文档的 CC-BY 许可当作模型许可。再分发前需保留模型许可与 notices；本仓库只提供下载方式。
- SHA256：`64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff`
- 大小：3,758,596 bytes。

在仓库根目录执行 PowerShell：

```powershell
Invoke-WebRequest 'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task' -OutFile models/face_landmarker.task
(Get-FileHash models/face_landmarker.task -Algorithm SHA256).Hash
```

哈希应与上方一致。也可通过 `--model` 指定自行核实来源与许可的本地文件。
