# academic-pdf-zh-translator

把可读取的英文 SCI 期刊论文转换为保留原图表的中文精读版。调用模型负责译文、术语、人工确认和视觉复核。Python 脚本离线处理 PDF，不调用翻译接口。默认先出预览，用户确认后才允许全文输出。

## 安装和调用

把整个目录放入 Codex 用户级技能目录，目录名保持为 `academic-pdf-zh-translator`。Windows 可在该目录执行 `powershell -NoProfile -File .\install.ps1`，按当前用户安装到 `$HOME\.agents\skills`，已有同名目录时拒绝覆盖。其他系统可将整个目录复制到 `~/.agents/skills/`。若个人目录暂不可写，可在任意项目中直接指定此目录下 SKILL.md 的完整路径。调用时输入「使用 $academic-pdf-zh-translator 将当前论文翻译成中文 PDF，先生成保留原图表的预览」。每篇论文单独建一个工作目录。

## 运行环境

使用 Python 3.11 或 3.12。已验证 Python 3.12。先运行 `python -c "import pypdf,pdfplumber,pdfminer,pypdfium2,reportlab,PIL"`。缺少依赖时在获准的 Python 环境运行 `python -m pip install -r requirements.txt`。若 Windows 的 python 是商店占位程序，直接指定运行环境自带的 python.exe。OCR 可选，需本机 Tesseract 和相应语言包。不会在线下载论文或字体。

默认寻找本地宋体、微软雅黑粗体及 Times New Roman 系列。找不到时可编辑任务里的 style.json，在 fonts 中填写具备嵌入许可的 TrueType 字体文件绝对路径，或相对任务目录的路径。regular 与 bold 必须覆盖所用汉字。可用思源宋体的静态 TrueType 版本。CFF 轮廓的 OTF 不能直接交给当前排版器。字体文件无须随技能分发。

## 执行顺序

以下以 PowerShell 为例。首次设置脚本位置和 Python 路径后，可以在任意可写目录执行。变量 $skill 指向本目录，$job 使用独立空目录。命令均由调用技能的模型执行。若输入文件名中有空格，请使用引号。

```powershell
$skill = Join-Path $HOME '.agents\skills\academic-pdf-zh-translator'
$script = Join-Path $skill 'scripts\paper.py'
$py = 'python'
$job = 'paper-work'
& $py $script init $job --source '.\article.pdf'
& $py $script status $job
```

先阅读 [定位与版面规则](references/layout.md) 和结构定位结果，核实自动候选。扫描或乱码页仅在正常提取失败时用 `init 新目录 --source 文件 --ocr --lang eng`；缺少本地 OCR 时，按原图人工转录分区。保留上一任务以便对照。修正 plan.json，填好 terms.json。

```powershell
& $py $script review $job --checked
& $py $script pending $job --limit 4
& $py $script put $job --batch '.\batch.json'
& $py $script status $job
```

反复读取 pending.json 并逐段翻译。batch.json 是键为请求 ID、值为中文字符串的 UTF-8 JSON 对象，例如 `{"p001b002":"摘要","p001b003":"施肥与土壤有机碳含量的变化有关[1]。"}`。真实 ID 由本次定位决定。put 会检查权限范围、跳过相同译文并阻止误覆盖。明确校订用 `--revise`，可在 drafts.json 的 history 取回旧值。

```powershell
& $py $script preview $job
```

交付 preview.pdf、preview_comparison.pdf 和补完复核结果的 preview_report.md 后停止。用户明确确认当前版本后才执行下一组命令。完成剩余 pending 批次后才能运行 full。

```powershell
& $py $script approve $job --confirmed
& $py $script pending $job --limit 4
& $py $script put $job --batch '.\next.json'
& $py $script full $job
```

交付 translated.pdf 与核对后的 quality_report.md。每次排版保留独立的渲染目录、audit.json 和报告初稿。工作目录包含论文数据，仅存放在本地。不得将作业缓存复制到技能目录。

## 续作与故障处理

- 中断后用原任务目录执行 status 和 pending。state.json 记录源 PDF 的 SHA-256、定位缓存、已生成版本和确认信息。增量译文逐批原子写入。原文文字修改使该片段失效。修改版面、预览译文、字体或 PDF 会使批准失效。不要手工篡改 state.json。原件移动后只可把 source 改为散列完全一致的文件路径。
- 脚本拒绝重复初始化。初次提取异常中断且尚无 state.json 时用另一空目录重建。已有译文保留在原作业中。修改 plan.json 后须重新复核。翻译过程中不得覆盖原 PDF。
- 无法容纳时先检查段落边界、连字符、长网址、上下标、可用空白及错误的栏序。文字层和受保护对象相交时先缩小错误选区。仍冲突则给出原页、冲突区域和局部调整选项，等用户确认。不要强制降低字号。
- 若脚本报保护区有差异，查看当次输出目录中的 diff 图片。该次输出不会替换已发布版本。矢量文字、旋转页、非标准裁剪框、复杂嵌套表单、文字裁切路径以及混合扫描层须人工检查或专门转换。任何未解决问题都必须在报告注明。
- 报告是自动核查底稿。逐段检查假阳性、未识别引文与科学含义，逐页检查渲染图，再写入结论。数字核查会受跨栏断点和中英文数字表达影响。

## 验证

从另一个目录运行 `python 完整路径/tests/test_workflow.py`。测试动态生成无外部数据的期刊样本，并验证跨进程恢复、预览限制、完整排版、检索、表格、公式、图像和扫描页保护。实文使用前还需按版面规则复核当前论文。
