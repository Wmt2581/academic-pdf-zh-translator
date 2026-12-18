# 英文 SCI 论文中文精读 · academic-pdf-zh-translator

同一套本地 PDF 核心提供 Codex、Claude Code、TRAE 中国版、豆包工作、DeepSeek Harness 五个入口，也可独立使用 Python。模型逐段翻译并校核，程序只负责解析、原位替换、排版和质量检测。默认直接处理全文指定章节，按 `期刊英文名+中文译题.pdf` 命名，附同名 Markdown 质量报告。脚本不自动上传论文，不需要额外翻译 API。选择在线模型时，请先确认原文可以交给该服务处理。

**第一次使用 DeepSeek Harness**　建议先在一个项目试用。把下方路径替换为论文所在的现有项目，在源码根目录执行安装命令，然后用 Harness 打开该项目，输入本页给出的调用指令。只安装到该项目，不改用户级设置。

```text
python tools/portable.py install deepseek-harness --project "项目路径"
```

[查看测试范围与已知限制](tests/verification.md)

## 快速使用

下载并完整解压源码，进入含 `SKILL.md` 的目录。先执行 `python scripts/doctor.py`。生成安装目录只需 Python 标准库，排版还需要下文列出的 PDF 依赖和字体。若 python 指向商店占位程序，换成已安装的 Python 3.11 或 3.12 的完整路径。

| 客户端 | 安装或导入方式 | 调用 |
|---|---|---|
| DeepSeek Harness | `python tools/portable.py install deepseek-harness` | `/academic-pdf-zh-translator` |
| Codex | `python tools/portable.py install codex` | `$academic-pdf-zh-translator` |
| Claude Code | `python tools/portable.py install claude-code` | `/academic-pdf-zh-translator` |
| TRAE 中国版 | `python tools/portable.py install trae` 或使用下方导入文件 | 在本地任务中选择本技能 |
| 豆包工作 | 按下方方法生成 doubao 目录，使用客户端提供的个人技能导入入口 | 在工作任务中指定本技能 |
| 独立 Python | 直接使用 `scripts/paper.py` 或生成 python 目录 | 按下方命令运行，译文由用户选择的模型提供 |

推荐指令为「翻译当前目录的英文 SCI 论文，保留图表、题注、公式和引用，直接交付完整中文 PDF 和质量报告」。使用 DeepSeek Harness 时可直接输入以下内容。

```text
/academic-pdf-zh-translator 请翻译当前目录的英文论文，完成全文校核后按期刊英文名+中文译题命名。
```

### 用户级与项目级

install 默认写入所选客户端的用户目录。追加 `--dry-run` 可先查看目标，追加 `--project "项目路径"` 则只对指定项目安装。也可以使用 `--skills-root "自定义技能根目录"`。相同内容重复执行会跳过，已有不同文件时停止，不覆盖自定义版本。Windows 原有的 `install.ps1` 仍可安装 Codex 版本。

- DeepSeek Harness 默认使用 `~/.dsh/skills`，设置 DSH_HOME 时使用其 skills 子目录。项目使用 `.dsh/skills`。须直接放置 `academic-pdf-zh-translator/SKILL.md`，不要多嵌套一层下载目录。它也可发现部分共享技能目录。如已有同名版本，请检查实际加载的路径。详见 [官方目录说明](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/skill/skill-filesystem/README.md) 和 [调用方式](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/skill/tool-skill/README.zh.md)。
- [Codex](https://developers.openai.com/codex/skills/) 用户与项目均使用各自根目录下的 `.agents/skills`。[Claude Code](https://code.claude.com/docs/en/skills) 使用 `.claude/skills`。[TRAE 中国版](https://docs.trae.cn/work_skills) 用户目录为 `~/.trae-cn/skills`，项目目录为 `.trae/skills`。本地安装无需修改客户端配置或凭据。

### 豆包工作与 TraeWork

在源码目录中运行以下命令。Windows 也可双击 `build-windows.cmd`，脚本会尝试寻找本地 Python。也可先将环境变量 PDFZH_PYTHON 设为 Python 解释器的完整路径。

```text
python tools/portable.py build --archives
```

`dist/` 下按平台分目录生成独立副本，`dist/checksums.json` 记录校验值。需要导入文件时使用 `dist/imports/academic-pdf-zh-translator-doubao.zip` 或 `dist/imports/academic-pdf-zh-translator-trae.zip`，二者根目录均有 SKILL.md。若客户端只接受文件夹，选择对应平台下的 `academic-pdf-zh-translator`。直接下载的仓库压缩包多一层目录，不能当作上述导入文件。若无上传入口、无法运行 Python 或所用版本只有普通聊天，可参照 [翻译交接](references/exchange.md)，仅把用户同意提供的段落交给模型，排版留在本机。

这里适配的是可导入本地技能资源的工作任务。未部署豆包应用插件、MCP 服务或公开技能商店条目。平台对账号、工具权限和执行位置的要求以客户端实际情况为准。参阅 [豆包工作技能接入说明](https://open.doubao.com/document/doubao-developer-guide/skill-integration-guide)。

### 只生成一个版本

```text
python tools/portable.py build --target deepseek-harness --out "build-dsh"
python tools/portable.py build --target python --out "build-core"
```

输出目录若已有不同内容，请另选目录。生成器仅复制白名单中的通用文件，排除作业目录、论文、译稿、缓存与字体。不要把项目数据保存在源码目录。各客户端在同一台电脑上可复用同一任务目录，勿同时编辑同一份任务。

## 运行环境

使用 Python 3.11 或 3.12。先运行 `python scripts/doctor.py`，确认 ready 为 true。ocr 为 false 时仍可处理文字型 PDF。已验证 Python 3.12。先运行 `python -c "import pypdf,pdfplumber,pdfminer,pypdfium2,reportlab,PIL"`。缺少依赖时在获准的 Python 环境运行 `python -m pip install -r requirements.txt`。若 Windows 的 python 是商店占位程序，直接指定运行环境自带的 python.exe。OCR 可选，需本机 Tesseract 和相应语言包。不会在线下载论文或字体。

默认寻找本地宋体、微软雅黑粗体及 Times New Roman 系列。找不到时可编辑任务里的 style.json，在 fonts 中填写具备嵌入许可的 TrueType 字体文件绝对路径，或相对任务目录的路径。regular 与 bold 必须覆盖所用汉字。可用思源宋体的静态 TrueType 版本。CFF 轮廓的 OTF 不能直接交给当前排版器。字体文件无须随技能分发。

## 执行顺序

以下以 PowerShell 为例。首次设置脚本位置和 Python 路径后，可以在任意可写目录执行。变量 $skill 指向本目录，$job 使用独立空目录。命令均由有权限的模型或本机操作者执行。若输入文件名中有空格，请使用引号。

```powershell
$skill = (Get-Location).Path  # 在解压后的技能目录执行
$script = Join-Path $skill 'scripts\paper.py'
$py = 'python'
$job = Join-Path $HOME 'paper-work'  # 可改为有写权限的外部作业目录
& $py $script init $job --source (Join-Path $HOME 'article.pdf')
& $py $script status $job
```

先阅读 [定位与版面规则](references/layout.md) 和结构定位结果，核实自动候选。扫描或乱码页仅在正常提取失败时用 `init 新目录 --source 文件 --ocr --lang eng`。缺少本地 OCR 时，按原图人工转录分区。保留上一任务以便对照。修正 plan.json，填好 terms.json。

## 题名与输出

初始化后，模型依据论文首页核实 metadata.json 中的 journal_en（正式英文刊名）和 title_en（完整英文题名），根据摘要和研究内容把完整中文译题写入 title_zh。核查冒号后的副标题、化学式、专名和限定词。脚本只提取候选信息，不臆造缺失刊名。译题用于文件名和报告，原页中的英文题目保持不变。若使用纯文字交接，可由首批回复补齐译题。旧作业首次运行 status 时会自动建立缺失的 metadata.json。

以示例刊名和题目为例，生成的两个文件为 `Journal of Agronomy+稻田土壤碳的季节变化.pdf` 和 `Journal of Agronomy+稻田土壤碳的季节变化.md`。加号为半角，前后不额外加空格。保留英文刊名的大小写与内部空格。文件名中的系统禁用字符替换成全角字符，报告中保留完整译题。若同名文件已存在，将新文件放入 version-2 等独立目录。若单个文件名超长，保留译稿，先核对元数据，不自行删减译题。

## 全文翻译

```powershell
& $py $script review $job --checked
& $py $script pending $job --limit 4
& $py $script put $job --batch (Join-Path $job 'batch.json')
& $py $script status $job
```

若模型无法运行本机脚本，用 [request 与 accept](references/exchange.md) 替代 pending 与 put。该模式会校验批次、请求范围和重复键，不会自动提交任何内容。

反复读取 pending.json 并逐段翻译。batch.json 是键为请求 ID、值为中文字符串的 UTF-8 JSON 对象，例如 `{"p001b002":"摘要","p001b003":"施肥与土壤有机碳含量的变化有关[1]。"}`。真实 ID 由本次定位决定。put 会检查权限范围、跳过相同译文并阻止误覆盖。明确校订用 `--revise`，可在 drafts.json 的 history 取回旧值。

处理所有批次并校核后直接生成全文。review 是执行模型对结构的内部检查。分批大小只影响单次工作量。

```powershell
& $py $script full $job
```

交付按上述规则命名的 PDF 和核对后的同名 Markdown 质量报告。也可以在 init、review 或 full 命令中附加 `--journal "Journal of Agronomy" --title-zh "稻田土壤碳的季节变化"` 设置对应字段。每次排版保留独立渲染目录、audit.json 和报告初稿。工作目录包含论文数据，仅存放在本地。不得将作业缓存复制到技能目录。

## 续作与故障处理

- 中断后用原任务目录执行 status 和 pending。state.json 记录源 PDF 的 SHA-256、定位缓存和输出文件。增量译文逐批原子写入。原文文字修改使该片段失效。修改题名或排版不必重复翻译。原件移动后只可把 source 改为散列完全一致的文件路径。
- 脚本拒绝重复初始化。初次提取异常中断且尚无 state.json 时用另一空目录重建。已有译文保留在原作业中。修改 plan.json 后须重新复核。翻译过程中不得覆盖原 PDF。
- 无法容纳时先检查段落边界、连字符、长网址、上下标、可用空白及错误的栏序。文字层和受保护对象相交时先缩小错误选区。仍冲突则给出原页、冲突区域和局部调整选项，等用户确认。不要强制降低字号。
- 若脚本报保护区有差异，查看当次输出目录中的 diff 图片。该次输出不会替换已发布版本。矢量文字、旋转页、非标准裁剪框、复杂嵌套表单、文字裁切路径以及混合扫描层须人工检查或专门转换。任何未解决问题都必须在报告注明。
- 报告是自动核查底稿。逐段检查假阳性、未识别引文与科学含义，逐页检查渲染图，再写入结论。数字核查会受跨栏断点和中英文数字表达影响。

## 验证

从另一个目录运行 `python 完整路径/tests/test_workflow.py`。测试动态生成无外部数据的期刊样本，并验证跨进程恢复、全文直出、双文件命名、同名保护、检索、表格、公式、图像和扫描页保护。实文使用前还需按版面规则复核当前论文。


在源码根目录运行 `python -m unittest discover -s tests -p "test_*.py" -v`，可一并测试五个平台的目录、独立核心、安装路径、跨客户端续作与异常拒绝。详见 [验证记录](tests/verification.md)。
