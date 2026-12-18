## DeepSeek Harness 本地会话

用 `/academic-pdf-zh-translator` 调用。以 Harness 加载本技能时标明的基础目录为准。技能必须位于被扫描目录的直接子目录内，保留完整的 scripts、references 和 assets。若存在多个同名版本，核对本次加载的目录。在本机授权项目中运行命令，分别检查当前执行主机能否访问技能目录、原文和作业目录，避免跨主机混用路径或转移论文。

使用 `python "<技能目录>/scripts/doctor.py" --workdir "<项目目录>"` 检查环境。通过后用同一解释器执行 paper.py。先尝试 status 查找已保存进度，长论文分小批读写。使用可用的文件、终端和图像工具核验本次输出。若当前模式只能编辑文件而无法查看渲染图，注明仍待视觉核验。若执行主机无法运行 Python，则采用 [本机交接](references/exchange.md) 的 request 和 accept 流程。处理完全部批次即执行 full，按期刊英文名+中文译题交付 PDF 和报告。
