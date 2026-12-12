"""按固定 40 位提交 SHA 验收 GitHub Actions（不检查实时 main）。

用法：
  python scripts/check_ci_green.py --target-sha <完整40位SHA> --json

需要环境：GITHUB_TOKEN（只读 repo 权限即可）；仓库从 GITHUB_REPOSITORY 或 origin 推断。
"""

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

REQUIRED_WORKFLOW = "WMS CI"


def repo_slug() -> str:
    env = os.environ.get("GITHUB_REPOSITORY")
    if env:
        return env
    url = subprocess.check_output(
        ["git", "remote", "get-url", "origin"], text=True
    ).strip()
    match = re.search(r"github\.com[:/](.+?/.+?)(?:\.git)?$", url)
    if not match:
        raise RuntimeError("无法从 origin 推断 GitHub 仓库，请设置 GITHUB_REPOSITORY")
    return match.group(1)


def fetch_check_runs(repo: str, sha: str, token: str) -> list[dict]:
    url = f"https://api.github.com/repos/{repo}/commits/{sha}/check-runs?per_page=100"
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "User-Agent": "wms-ci-sha-check",
    })
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp).get("check_runs", [])


def main() -> int:
    parser = argparse.ArgumentParser(description="固定提交 SHA 的 CI 验收")
    parser.add_argument("--target-sha", required=True, help="完整 40 位提交 SHA")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args()

    sha = args.target_sha.strip()
    result = {"targetSha": sha, "ok": False, "checks": [], "errors": []}
    if not re.fullmatch(r"[0-9a-fA-F]{40}", sha):
        result["errors"].append("target-sha 必须是完整 40 位十六进制 SHA")
        print(json.dumps(result, ensure_ascii=False) if args.json else "target-sha 格式错误", file=sys.stderr)
        return 2

    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        result["errors"].append("缺少 GITHUB_TOKEN")
        print(json.dumps(result, ensure_ascii=False) if args.json else "缺少 GITHUB_TOKEN", file=sys.stderr)
        return 2

    try:
        repo = repo_slug()
        runs = fetch_check_runs(repo, sha, token)
        relevant = [r for r in runs if r.get("name") == REQUIRED_WORKFLOW]
        if not relevant:
            result["errors"].append(f"未找到 {REQUIRED_WORKFLOW} 的 check run")
        for run in relevant:
            result["checks"].append({
                "name": run.get("name"),
                "status": run.get("status"),
                "conclusion": run.get("conclusion"),
                "html_url": run.get("html_url"),
            })
        result["ok"] = bool(relevant) and all(
            r.get("status") == "completed" and r.get("conclusion") == "success" for r in relevant
        )
        if not result["ok"] and not result["errors"]:
            result["errors"].append("存在未完成或未成功的 CI 检查")
    except (urllib.error.URLError, subprocess.SubprocessError, RuntimeError, ValueError) as exc:
        result["errors"].append(str(exc))

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"目标SHA: {sha} -> {'PASS' if result['ok'] else 'FAIL'}")
        for err in result["errors"]:
            print(f"  - {err}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
