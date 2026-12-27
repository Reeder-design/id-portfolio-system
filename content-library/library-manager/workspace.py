from __future__ import annotations

import subprocess
import hashlib
import json
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass
class CheckResult:
    label: str
    ok: bool
    detail: str


def _run(root: Path, args: list[str], *, check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=root,
        capture_output=True,
        text=True,
        check=check,
    )


def git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return _run(root, ["git", *args])


def current_branch(root: Path) -> str:
    result = git(root, "branch", "--show-current")
    return result.stdout.strip() if result.returncode == 0 else ""


def changed_paths(root: Path) -> list[dict[str, str]]:
    result = git(root, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all")
    if result.returncode != 0:
        return []
    changes: list[dict[str, str]] = []
    prefix = "content-library/"
    for raw in result.stdout.split("\0"):
        if len(raw) < 4:
            continue
        status = raw[:2]
        path = raw[3:]
        # Git porcelain paths are relative to the repository, even when run in the subfolder.
        # Keep unrelated portfolio edits visible so the existing publish lock rejects them.
        path = path[len(prefix):] if path.startswith(prefix) else f"outside/{path}"
        changes.append({"status": status, "path": path})
    return changes


def _kind(status: str) -> str:
    if status == "??" or "A" in status:
        return "added"
    if "D" in status:
        return "removed"
    return "updated"


def summarize_changes(root: Path) -> dict:
    changes = changed_paths(root)
    buckets: dict[str, set[str]] = {"added": set(), "updated": set(), "removed": set()}
    other: list[str] = []
    generated = False

    for change in changes:
        path = change["path"]
        if path.startswith("items/") and path != "items/.gitkeep":
            parts = Path(path).parts
            if len(parts) >= 2:
                buckets[_kind(change["status"])].add(parts[1])
            continue
        if path in {"library-data/items.json", "library-data/public-files.json"}:
            generated = True
            continue
        other.append(path)

    added = sorted(buckets["added"])
    updated = sorted(buckets["updated"] - buckets["added"] - buckets["removed"])
    removed = sorted(buckets["removed"])
    item_count = len(set(added) | set(updated) | set(removed))

    return {
        "branch": current_branch(root),
        "count": len(changes),
        "item_count": item_count,
        "has_changes": bool(changes),
        "added": added,
        "updated": updated,
        "removed": removed,
        "generated": generated,
        "other": sorted(other),
        "raw": changes,
    }


def run_validation(root: Path) -> list[CheckResult]:
    checks = [
        ("Library metadata", [sys.executable, "scripts/validate-library.py"]),
        ("Item files and generated pages", [sys.executable, "scripts/validate-manager-workspace.py"]),
        ("Generated site is current", [sys.executable, "scripts/build-library.py", "--check"]),
        ("Preview support", [sys.executable, "scripts/validate-item-pages.py"]),
    ]
    results: list[CheckResult] = []
    for label, command in checks:
        result = _run(root, command)
        output = (result.stdout or result.stderr or "").strip()
        if result.returncode == 0:
            last_line = output.splitlines()[-1] if output else "Passed"
            results.append(CheckResult(label, True, last_line))
        else:
            detail = output.splitlines()[-1] if output else "Validation failed."
            results.append(CheckResult(label, False, detail))
    return results


def validation_ok(results: list[CheckResult]) -> bool:
    return bool(results) and all(result.ok for result in results)


def _remote_position(root: Path) -> tuple[int, int] | None:
    result = git(root, "rev-list", "--left-right", "--count", "HEAD...origin/main")
    if result.returncode != 0:
        return None
    parts = result.stdout.strip().split()
    if len(parts) != 2:
        return None
    return int(parts[0]), int(parts[1])


def release_review(root: Path) -> dict:
    prefix = git(root, "rev-parse", "--show-prefix")
    if prefix.returncode or prefix.stdout.strip() != "content-library/":
        return {"error": "Open Library Manager from inside the portfolio checkout."}
    if git(root, "status", "--porcelain=v1", "-z").returncode:
        return {"error": "Git could not inspect the changes. Resolve the error and review again."}
    proposal = _run(root, [sys.executable, "scripts/build-public-site.py", "--review"])
    if proposal.returncode:
        return {"error": "Resolve unexpected files in the item folders before publishing."}
    summary = summarize_changes(root)
    head = git(root, "rev-parse", "HEAD")
    if head.returncode:
        return {"error": "Cannot read the current revision."}
    if summary["other"]:
        return {"error": "Handle unrelated changes separately before publishing library items."}
    snapshot = json.dumps([head.stdout, proposal.stdout, summary["raw"]], sort_keys=True)
    return {
        "token": hashlib.sha256(snapshot.encode()).hexdigest(),
        "paths": sorted(json.loads(proposal.stdout)),
        "manifest": proposal.stdout,
        "changes": summary["raw"],
    }


def publish(root: Path, reviewed_token: str) -> dict:
    summary = summarize_changes(root)
    if summary["branch"] != "main":
        return {"ok": False, "message": "Publishing is only available from the local main branch. Switch to main and pull the latest version first."}
    if not summary["has_changes"]:
        return {"ok": False, "message": "There are no local library changes to publish."}
    if summary["other"]:
        return {
            "ok": False,
            "message": "There are local changes outside Library Manager content. Nothing was published so those files cannot be committed by accident.",
            "other": summary["other"],
        }

    checks = run_validation(root)
    if not validation_ok(checks):
        return {"ok": False, "message": "Validation found something that needs attention. Nothing was published.", "checks": checks}

    review = release_review(root)
    if not reviewed_token or reviewed_token != review.get("token"):
        return {"ok": False, "message": "Files changed since review. Reload and check this batch again."}

    fetch = git(root, "fetch", "origin")
    if fetch.returncode != 0:
        return {"ok": False, "message": "Could not check GitHub for newer changes. Nothing was published."}

    position = _remote_position(root)
    if position is None:
        return {"ok": False, "message": "Could not compare your local copy with GitHub. Nothing was published."}
    ahead, behind = position
    if ahead or behind:
        if behind:
            message = "GitHub has newer changes than this local copy. Pull/sync main first, then reopen Review & Publish."
        else:
            message = "This local main branch already has unpublished Git commits. Publish them or reconcile them before using Library Manager publishing."
        return {"ok": False, "message": message, "ahead": ahead, "behind": behind}

    if release_review(root).get("token") != reviewed_token:
        return {"ok": False, "message": "The batch changed. Review again before publishing."}
    manifest = root / "library-data/public-files.json"
    if manifest.is_symlink() or manifest.resolve() != manifest:
        return {"ok": False, "message": "The public file list must be a regular local file."}
    manifest.write_text(review["manifest"], encoding="utf-8")
    paths = {change["path"] for change in review["changes"]}
    paths.add("library-data/public-files.json")
    add = git(root, "--literal-pathspecs", "add", "--", *sorted(paths))
    if add.returncode != 0:
        return {"ok": False, "message": "Could not prepare the library changes for publishing."}

    staged = git(root, "diff", "--cached", "--quiet")
    if staged.returncode == 0:
        return {"ok": False, "message": "No Library Manager content changes were ready to publish."}

    checked = _run(root, [sys.executable, "scripts/build-public-site.py", "--check"])
    index = git(root, "diff", "--cached", "--name-only", "-z", "--no-renames")
    staged_paths = set(index.stdout.split("\0")) - {""}
    allowed = {f"content-library/{path}" for path in paths}
    if (staged.returncode != 1 or checked.returncode or index.returncode
            or not staged_paths.issubset(allowed) or git(root, "diff", "--quiet").returncode
            or manifest.read_text(encoding="utf-8") != review["manifest"]):
        return {"ok": False, "message": "The staged files differ from the review. Inspect the local changes."}

    message = f"Publish Learning Content Lab updates ({date.today().isoformat()})"
    commit = git(root, "commit", "-m", message)
    if commit.returncode != 0:
        return {"ok": False, "message": "Git could not create the publish commit. Nothing was pushed to GitHub.", "detail": (commit.stderr or commit.stdout).strip()}

    push = git(root, "push", "origin", "main")
    if push.returncode != 0:
        return {
            "ok": False,
            "message": "Could not confirm the push. Your commit is preserved locally. Check GitHub before retrying.",
            "detail": (push.stderr or push.stdout).strip(),
        }

    sha = git(root, "rev-parse", "--short", "HEAD").stdout.strip()
    return {"ok": True, "message": "Published to GitHub successfully.", "sha": sha, "checks": checks}
