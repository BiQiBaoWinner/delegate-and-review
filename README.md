# delegate-and-review

一个可跨项目使用的 Codex Skill。Codex 拆解任务、编写任务单并验收，DeepSeek V4.1 Flash 通过 CC Switch 执行范围明确的文本子任务。每次派工交付一个文本文件，例如 CSV、Markdown 或代码草稿。文件编辑、测试和最终交付由 Codex 负责。

## 派工与验收流程

![多层级派工与验收流程图](assets/delegate-and-review.png)

[下载 Draw.io 可编辑源文件](assets/delegate-and-review.drawio)

## 安装

已在 macOS 验证。需要 Codex、Python 3、VS Code 的 Claude Code 扩展、CC Switch 和有效的 OpenCode Go 订阅。脚本使用 Python 标准库，并在 VS Code 的默认扩展目录查找 Claude Code 内置的可执行文件。

### 从 GitHub 安装

在终端复制运行下面的命令。需要 `curl` 和 `tar`，默认安装到 `~/.agents/skills/delegate-and-review/`。如果已存在同名目录，命令会提示并停止。

```sh
(
  skills_dir="${CODEX_SKILLS_DIR:-$HOME/.agents/skills}"
  skill_dir="$skills_dir/delegate-and-review"
  if [ -e "$skill_dir" ] || [ -L "$skill_dir" ]; then
    printf '已存在：%s\n' "$skill_dir" >&2
    exit 1
  fi
  set -e
  stage="$(mktemp -d)"
  trap 'rm -r -- "$stage"' EXIT
  curl -fsSL --max-time 120 \
    https://codeload.github.com/BiQiBaoWinner/delegate-and-review/tar.gz/refs/heads/main \
    -o "$stage/skill.tar.gz"
  tar -xzf "$stage/skill.tar.gz" -C "$stage"
  mkdir -p "$skills_dir"
  mkdir "$skill_dir"
  cp -R "$stage/delegate-and-review-main/." "$skill_dir/"
)
```

如果下载的是 ZIP，把解压得到的文件夹重命名为 `delegate-and-review`，再移入 `~/.agents/skills/`。

安装后，在任意项目打开新的 Codex 会话并选择 `$delegate-and-review`。如果技能列表未刷新，重启 Codex。 [Codex Skills 文档](https://learn.chatgpt.com/docs/build-skills)

## 配置 CC Switch 和 OpenCode Go

1. 在已订阅 Go 的 OpenCode 工作区创建自己的 API Key。将密钥填入本机 CC Switch 的供应商配置，避免把它写进任务单、仓库或提交记录。 [OpenCode Go 文档](https://opencode.ai/docs/console/go/)
2. 在 CC Switch 的 **Claude Code** 页面添加 **OpenCode Go** 供应商，使用此名称以匹配脚本校验。优先使用预设。手动配置时，使用 Anthropic Messages 格式、Go 基础地址 `https://opencode.ai/inference/go/anthropic` 和自己的 Go Key。基础地址末尾无需附加 `/v1/messages`。把 Claude Code 的 `sonnet` 档位映射到 `deepseek-v4.1-flash`。若目录里找不到该模型，检查 Go 工作区的模型可用性和区域设置。 [OpenCode 的 Claude Code 配置说明](https://opencode.ai/docs/console/harnesses/claude-code/)
3. 在 **Claude Code → Routing** 启动本地路由，再将请求切到 **OpenCode Go**。保持 CC Switch 运行，并确保 Usage 能记录代理请求。脚本使用默认的 `~/.claude/settings.json` 和 `~/.cc-switch/cc-switch.db`。用一条虚构测试请求确认 Usage 中的实际供应商和模型与上面一致。 [CC Switch 路由指南](https://github.com/farion1231/cc-switch/blob/main/docs/guides/claude-codex-routing-guide-en.md)

## 调用示例

在 Codex 里输入下面这段文字。数据为演示虚构内容。

> 用 `$delegate-and-review` 汇总借阅记录。地理类已归还 3 本，历史类已归还 5 本，地理类未归还 4 本，地理类已归还 2 本。只汇总已归还的数量，按类别首次出现顺序输出 CSV，表头为 `类别,归还数量`。请让 DeepSeek 生成 CSV，再独立复算并保存验收记录。

如需单独检查派工脚本，可用 [任务单模板](assets/task.md) 写一份 UTF-8 的 `task.md`，然后在项目目录运行：

```sh
python3 "$HOME/.agents/skills/delegate-and-review/scripts/dispatch.py" task.md attempt-1.csv
```

输出路径须为新文件。整份任务单会通过 CC Switch 发送给 OpenCode Go，请仅放入获准外发的内容。Codex 沙箱对本机代理的访问可能需要执行审批。

## 验收流程

1. **定义标准。** 派工前明确输入、交付格式和可核对的条件。示例需核对表头、顺序、状态筛选和各类数量。
2. **核验路由。** 脚本在 Claude Code 成功返回后查验 CC Switch 代理记录。全部记录须匹配供应商和模型，最终一次响应须为 HTTP 200。同一路由的 `502 → 200` 可以保存产物，模型或供应商不符、最终失败以及缺少代理记录都会拦截。
3. **验收产物。** Codex 读取实际 CSV，独立复算地理类 5 本、历史类 5 本，再按 [验收记录模板](assets/review.md) 填写证据。内容检查失败时，写明差异并用新文件保存返工产物。

分享运行记录时，删除真实会话 ID、绝对路径和原始业务数据。本机 CC Switch 数据库、Claude Code 配置和订阅密钥应保存在本机。
