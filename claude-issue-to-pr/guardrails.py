from pathlib import Path


def bash_guardrail_hook(tool_input: dict) -> dict | None:
    """在 Bash 工具执行前否决危险命令。返回 None 表示放行。"""
    command = tool_input.get("command", "")
    blocked = ["git ", "gh ", "rm -rf", "sudo ", "| sh", "| bash"]
    for pattern in blocked:
        if pattern in command:
            return {
                "decision": "deny",
                "message": f"Blocked command pattern: {pattern!r}. "
                           f"Git operations are handled by the harness, not the agent.",
            }
    return None


def make_path_jail_hook(repo_path: Path):
    """返回一个 hook，拒绝仓库外或 .git/ 内的写操作。"""
    repo_resolved = repo_path.resolve()

    def hook(tool_input: dict) -> dict | None:
        target = tool_input.get("file_path") or tool_input.get("path")
        if not target:
            return None
        target_resolved = (repo_path / target).resolve() if not Path(target).is_absolute() else Path(target).resolve()
        try:
            target_resolved.relative_to(repo_resolved)
        except ValueError:
            return {"decision": "deny", "message": f"Path escapes repository: {target}"}
        if ".git" in target_resolved.parts:
            return {"decision": "deny", "message": "Writes inside .git/ are not allowed."}
        return None

    return hook
