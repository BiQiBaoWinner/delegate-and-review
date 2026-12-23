"""Submit a task sheet to DeepSeek using the VS Code Claude Code extension."""

import argparse
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import tempfile
import time
from urllib.parse import urlsplit
from uuid import uuid4


EXPECTED_ROUTE = ("OpenCode Go", "deepseek-v4.1-flash")


def find_claude():
    extensions = Path.home() / ".vscode" / "extensions"
    binaries = []
    for path in extensions.glob("anthropic.claude-code-*/resources/native-binary/claude"):
        match = re.fullmatch(r"anthropic\.claude-code-(\d+(?:\.\d+)*)(?:-.+)?", path.parents[2].name)
        if match and path.is_file():
            version = tuple(int(part) for part in match[1].split("."))
            binaries.append((version, path))
    if not binaries:
        raise RuntimeError("找不到 VS Code 扩展内置的 Claude Code")
    return max(binaries)[1]


def check_local_route(db):
    settings = Path.home() / ".claude" / "settings.json"
    env = json.loads(settings.read_text(encoding="utf-8")).get("env", {})
    endpoint = urlsplit(env.get("ANTHROPIC_BASE_URL", ""))
    if endpoint.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise RuntimeError("Claude Code 用户配置没有指向本地路由")

    active = db.execute("""
        SELECT name FROM providers WHERE app_type = 'claude' AND is_current = 1
    """).fetchall()
    if active != [(EXPECTED_ROUTE[0],)]:
        raise RuntimeError("CC Switch 当前 Claude Code 供应商需要选中 OpenCode Go")


def verify_route(db, session):
    for _ in range(20):
        requests = db.execute("""
            SELECT p.name, r.model, r.status_code
            FROM proxy_request_logs AS r
            LEFT JOIN providers AS p ON p.id = r.provider_id AND p.app_type = r.app_type
            WHERE r.app_type = 'claude' AND r.data_source = 'proxy' AND r.session_id = ?
            ORDER BY r.created_at, r.rowid
        """, (session,)).fetchall()
        if requests:
            if any((provider, model) != EXPECTED_ROUTE for provider, model, _ in requests):
                raise RuntimeError(f"会话 {session} 的代理记录与指定路由不符")
            # CC Switch stores timestamps in seconds. rowid breaks ties between retries.
            statuses = [status for _, _, status in requests]
            if statuses[-1] == 200:
                return statuses
        time.sleep(0.25)
    if requests:
        raise RuntimeError(f"会话 {session} 的最终代理响应为 HTTP {statuses[-1]}")
    raise RuntimeError(f"CC Switch 中找不到会话 {session} 的代理记录")


def dispatch(task, output):
    if output.exists():
        raise RuntimeError(f"输出文件已存在：{output}")
    prompt = task.read_text(encoding="utf-8")
    if not prompt.strip():
        raise RuntimeError("任务单为空")

    binary = find_claude()
    database = Path.home() / ".cc-switch" / "cc-switch.db"
    session = str(uuid4())
    with sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True) as db:
        check_local_route(db)
        with tempfile.TemporaryDirectory(prefix="codex-deepseek-") as directory:
            result = subprocess.run(
                [binary, "--model", "sonnet", "--session-id", session,
                 "--output-format", "json", "--max-turns", "1", "--tools", "",
                 "--disallowedTools", "mcp__*", "-p"],
                input=prompt, text=True, capture_output=True,
                cwd=directory, timeout=180,
            )
        if result.returncode != 0:
            raise RuntimeError(f"Claude Code 退出码 {result.returncode}，会话 {session}，请查看 CC Switch 请求记录")
        response = json.loads(result.stdout)
        if response.get("session_id") != session or response.get("is_error") or response.get("subtype") != "success":
            raise RuntimeError(f"Claude Code 未完成会话 {session}")
        content = response.get("result")
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError(f"会话 {session} 的产物为空")
        statuses = verify_route(db, session)

    with output.open("x", encoding="utf-8") as file:
        file.write(content)
        if not content.endswith("\n"):
            file.write("\n")
    status_history = " → ".join(map(str, statuses))
    print(f"已写入 {output}，路由 {EXPECTED_ROUTE[0]} / {EXPECTED_ROUTE[1]} / HTTP {status_history}，会话 {session}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", type=Path, help="UTF-8 任务单")
    parser.add_argument("output", type=Path, help="本次产物路径")
    args = parser.parse_args()
    try:
        dispatch(args.task, args.output)
    except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
