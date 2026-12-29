import asyncio
import os
import subprocess
from pathlib import Path
from github import Github
from claude_agent_sdk import query, ClaudeAgentOptions, AssistantMessage, TextBlock
from guardrails import bash_guardrail_hook, make_path_jail_hook

# ---------- 配置 ----------
GITHUB_TOKEN = os.environ["GITHUB_TOKEN"]
REPO_NAME = os.environ["GITHUB_REPOSITORY"]
ISSUE_NUMBER = int(os.environ["ISSUE_NUMBER"])
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")  # SDK 自动读取


SYSTEM_PROMPT = """
You are working on a GitHub issue for the repository {repo}.
Make the smallest correct change that resolves the issue.
Only touch files directly relevant to the change.
Run the tests related to your change. Do not fix pre-existing failures
that are unrelated to the issue — report them in your summary instead.
Never run git or gh commands yourself.
Finish with a summary suitable for a pull request description.
"""


def run(cmd: str, cwd: Path | None = None) -> str:
    result = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Command failed: {cmd}\n{result.stderr}")
    return result.stdout.strip()


async def main():
    gh = Github(GITHUB_TOKEN)
    repo = gh.get_repo(REPO_NAME)
    issue = repo.get_issue(ISSUE_NUMBER)

    # 1. 隔离工作区：从干净 base 建新分支
    branch = f"agent/issue-{ISSUE_NUMBER}"
    workdir = Path("/tmp") / f"claude-issue-{ISSUE_NUMBER}"
    run(f"git clone --depth 1 https://x-access-token:{GITHUB_TOKEN}@github.com/{REPO_NAME}.git {workdir}")
    run(f"git checkout -B {branch}", cwd=workdir)

    # 2. 配置 Claude Agent SDK
    options = ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT.format(repo=REPO_NAME),
        cwd=str(workdir),
        allowed_tools=["Read", "Write", "Edit", "Glob", "Grep", "Bash"],
        hooks={
            "PreToolUse": [
                # Bash 护栏：拒绝 git/gh/rm -rf/sudo 等
                {"matcher": "Bash", "hooks": [bash_guardrail_hook]},
                # 路径监狱：写操作不得逃出仓库或进入 .git/
                {"matcher": "Write|Edit", "hooks": [make_path_jail_hook(workdir)]},
            ]
        },
        max_turns=30,  # 防止 agent 卡死
        # 关键：不使用 bypassPermissions，让 hooks 和默认权限流生效
    )

    # 3. 运行一轮 agent，收集最终总结
    summary_parts = []
    prompt = f"Issue #{ISSUE_NUMBER}: {issue.title}\n\n{issue.body or ''}"
    async for message in query(prompt=prompt, options=options):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, TextBlock):
                    summary_parts.append(block.text)
    summary = "\n".join(summary_parts)

    # 4. 确定性检查：工作树是否真的变了？
    diff = run("git diff --stat", cwd=workdir)
    if not diff:
        print("No changes made. Aborting.")
        return
    print("=== Proposed Changes ===\n" + diff)

    # 5. 人工审批闸门
    if os.environ.get("CI") != "true":
        approval = input("\nType 'yes' to commit and open a draft PR: ").strip().lower()
        if approval != "yes":
            print("Aborted.")
            return
    else:
        # CI 环境下要求显式设置 ALLOW_PUSH=true，否则停在草稿阶段
        if os.environ.get("ALLOW_PUSH") != "true":
            print("CI mode: ALLOW_PUSH not set. Changes staged but not pushed.")
            return

    # 6. git 生命周期（确定性代码，非模型）
    run("git add -A", cwd=workdir)
    run(f'git commit -m "fix: address issue #{ISSUE_NUMBER} (Claude agent)"', cwd=workdir)
    run(f"git push origin {branch}", cwd=workdir)

    # 7. 创建草稿 PR，人工 review 后由人 merge
    pr = repo.create_pull(
        title=f"Claude: fix #{ISSUE_NUMBER} — {issue.title}",
        body=f"Closes #{ISSUE_NUMBER}\n\n{summary}",
        head=branch,
        base=repo.default_branch,
        draft=True,
    )
    print(f"Draft PR opened: {pr.html_url}")


if __name__ == "__main__":
    asyncio.run(main())
