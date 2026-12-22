# JXQi PDF

在 Windows 上双击 **dist\JXQi PDF.exe** 即可使用。程序会打开默认浏览器，不需要另装 Python。首次启动可能需要几秒钟。Word 转 PDF 需要本机已激活的 Microsoft Word，或已安装的 LibreOffice。

## 使用方法

将文件拖到对应工具卡片上，或先选择工具，再点击“选择文件”。处理结束后点击下载，浏览器会按自己的下载设置保存文件。请在关闭页面前下载结果。

| 工具 | 操作与输出 |
| --- | --- |
| 拆分 PDF | 点选缩略图，或输入页码。输入 3, 1-2 可按 3、1、2 的顺序提取。留空表示全部页面。选择“拆成多份 PDF”并填写每份页数，得到 ZIP。 |
| 合并 PDF | 添加两个或更多 PDF，用上下箭头调整顺序。 |
| 压缩 PDF | 选择文件后自动试压缩当前档位并显示大小。点击“对比全部”可依次测量六档，结果显示在选项旁。点击“停止对比”可在当前档完成后停止。选好后点击“开始压缩”并下载。 |
| PDF 转 Word | 输出 DOCX。可编辑模式提取文字、表格和图片。扫描件请选择“保留外观”，每页以一张图片放进 Word，不含 OCR。 |
| Word 转 PDF | 支持 DOC、DOCX。Windows 优先调用 Microsoft Word，导出失败后尝试 LibreOffice。请等待转换完成。 |

### 如何选择压缩等级

| 等级 | 适合场景 | 处理方式 |
| --- | --- | --- |
| 无损 | 需要保留画质 | 优化文件内部存储，不重采样图片 |
| 高清 | 打印、图表 | 优先保留图片细节 |
| 均衡（默认） | 日常阅读 | 兼顾画质和大小 |
| 小文件 | 分享讲义、缩小附件 | 降低图片分辨率，识别出的黑白扫描图保留灰阶，短边最多 1600 像素 |
| 强力 | 黑白试卷 | 将高对比度黑白扫描图转为单色，保留扫描正文像素尺寸 |
| 极限 | 文件大小受限 | 进一步压缩图片，识别出的黑白扫描图转为单色，短边最多 1200 像素 |

不同材料的压缩效果不同，多个档位可能得到相同大小。结果没有变小时会保留原文件内容。对比全部比试单档耗时更长。超过 32 MB 的原件只缓存当前档的输出，切回其他档时可能需要重新计算。

强力和极限模式对识别出的高对比度黑白扫描图使用 CCITT Group 4 编码。单色转换可能丢失浅色笔迹，极限模式可能影响小字和公式清晰度。请核对重要内容，或选用无损模式。

## 本机处理与限制

- 服务只监听 127.0.0.1 的随机端口，页面资源随程序提供。软件不将文件上传到外部转换服务。仅打开可信文档，Office 可能按本机设置处理外部链接。
- 文件总大小须小于 512 MB。仅预览前 36 页，页码输入覆盖全部页面。建议大文件分批处理。处理任务超时为 5 分钟。
- 不覆盖原件。处理使用临时副本，任务结束或返回结果后清理。关闭页面约 3 分钟后本地服务退出。如果浏览器休眠导致连接中断，可重新启动程序。
- 加密文件请先用原软件正常打开并解除打开密码。修改带签名的 PDF 可能使签名失效。复杂排版、字体、表单、书签和链接可能在转换或重新组合后发生变化，重要文件请核对输出。
- 若 Word 导出失败，请确认本机 Word 能打开该文档、已完成首次启动且没有待处理的对话框。也可以安装 LibreOffice，并让 soffice 可从 PATH 找到。

## 从 Python 源码运行

以下命令适用于 Windows PowerShell 和 64 位 Python 3.13。在源码目录中运行。

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
~~~

## 自测与打包

测试会在 build 目录生成独立样本。运行端到端测试需要本机 Chrome，验证 Word 导出需要 Word 或 LibreOffice。源代码测试使用 --source 参数，验证可执行文件时去掉该参数。

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe test_engine.py
.\.venv\Scripts\python.exe test_ui.py --source
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm "JXQi PDF.spec"
.\.venv\Scripts\python.exe test_ui.py
~~~

app.py 提供本地服务和任务隔离。engine.py 负责文档处理。templates 和 static 保存中文界面。程序使用 PyMuPDF、pdf2docx、python-docx 等第三方组件，重新分发前请核对各组件的许可条款。
