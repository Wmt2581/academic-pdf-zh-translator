## Claude Code 本地会话

通过 `/academic-pdf-zh-translator` 调用。技能根目录为 `${CLAUDE_SKILL_DIR}`，若客户端未替换该变量，使用此 SKILL.md 所在目录。先运行 `python "${CLAUDE_SKILL_DIR}/scripts/doctor.py" --workdir "."`，再用相同解释器运行 `python "${CLAUDE_SKILL_DIR}/scripts/paper.py" --help`。将用户指定的源 PDF 和工作目录解析为绝对路径，含空格时加引号。仅使用会话已经授予的权限。读取渲染图复核，完成全文后直接交付 PDF 和同名报告。
