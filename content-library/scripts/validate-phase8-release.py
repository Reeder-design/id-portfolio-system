from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DATE = "2026-09-15"


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"FAIL: {message}")


def run(root: Path, *args: str) -> None:
    result = subprocess.run(args, cwd=root, capture_output=True, text=True)
    if result.returncode != 0:
        detail = (result.stdout + "\n" + result.stderr).strip()
        raise SystemExit(f"FAIL: {' '.join(args)}\n{detail}")


def write_json(path: Path, payload: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def add_reference_fixtures(root: Path) -> None:
    items = root / "items"
    if items.is_symlink() or (items.exists() and any(p.name != ".gitkeep" for p in items.iterdir())):
        raise ValueError("Use an empty fixture folder")
    items.mkdir(exist_ok=True)

    interactive = items / "qa-branching-interaction"
    (interactive / "preview").mkdir(parents=True)
    (interactive / "source").mkdir()
    (interactive / "assets").mkdir()
    write_json(
        interactive / "item.json",
        {
            "title": "QA Branching Interaction",
            "slug": "qa-branching-interaction",
            "summary": "Internal release fixture for an HTML and JavaScript learning interaction.",
            "content_type": "Interactive Learning",
            "format": "HTML/CSS/JavaScript",
            "tools": ["HTML", "CSS", "JavaScript"],
            "tags": ["qa", "branching", "interaction"],
            "library_status": "stable",
            "preview_type": "interactive",
            "created": FIXTURE_DATE,
            "portfolio_status": "library-only",
        },
    )
    interaction_html = """<!doctype html><html><head><meta charset='utf-8'><title>QA interaction</title></head><body><main><h1>Choose a response</h1><button id='choice'>Ask a discovery question</button><p id='feedback'></p></main><script>document.getElementById('choice').addEventListener('click',()=>document.getElementById('feedback').textContent='Good choice: discover the need before proposing a solution.');</script></body></html>"""
    (interactive / "preview" / "index.html").write_text(interaction_html, encoding="utf-8")
    (interactive / "source" / "interaction-source.html").write_text(interaction_html, encoding="utf-8")

    storyline = items / "qa-storyline-package"
    (storyline / "preview" / "story_content").mkdir(parents=True)
    (storyline / "source").mkdir()
    (storyline / "assets").mkdir()
    write_json(
        storyline / "item.json",
        {
            "title": "QA Storyline Package",
            "slug": "qa-storyline-package",
            "summary": "Internal release fixture for Storyline source plus a published browser preview.",
            "content_type": "Interactive Learning",
            "format": "Storyline",
            "tools": ["Articulate Storyline"],
            "tags": ["qa", "storyline", "published-output"],
            "library_status": "stable",
            "preview_type": "interactive",
            "created": FIXTURE_DATE,
            "portfolio_status": "library-only",
        },
    )
    (storyline / "source" / "qa-reference.story").write_text(
        "QA fixture only. This tests .story source packaging; it is not an Articulate-authored binary.",
        encoding="utf-8",
    )
    (storyline / "preview" / "story.html").write_text(
        "<!doctype html><html><head><meta charset='utf-8'><title>Storyline QA preview</title></head><body><h1>Published Storyline preview fixture</h1><p>The Lab detected story.html as the launch page.</p></body></html>",
        encoding="utf-8",
    )
    (storyline / "preview" / "story_content" / "fixture.js").write_text("window.qaStorylineFixture = true;\n", encoding="utf-8")

    prompt = items / "qa-prompt-framework"
    (prompt / "preview").mkdir(parents=True)
    (prompt / "source").mkdir()
    (prompt / "assets").mkdir()
    write_json(
        prompt / "item.json",
        {
            "title": "QA Prompt Framework",
            "slug": "qa-prompt-framework",
            "summary": "Internal release fixture for a reusable text and prompt resource.",
            "content_type": "Prompt Library",
            "format": "Text/Markdown",
            "tools": ["Other"],
            "tags": ["qa", "prompt", "framework"],
            "library_status": "stable",
            "preview_type": "text",
            "created": FIXTURE_DATE,
            "portfolio_status": "library-only",
        },
    )
    prompt_text = "# QA Prompt Framework\n\nUse the supplied goal, audience, constraints, and success criteria to draft a reusable learning asset.\n"
    (prompt / "preview" / "prompt.md").write_text(prompt_text, encoding="utf-8")
    (prompt / "source" / "prompt.md").write_text(prompt_text, encoding="utf-8")


def validate_public_artifact(site: Path) -> None:
    expected = [
        "index.html",
        "css/styles.css",
        "css/public-lab-theme.css",
        "js/library.js",
        "js/public-guide.js",
        "../assets/site/reeder-design-favicon.svg",
        "library-data/items.json",
        "items/qa-branching-interaction/index.html",
        "items/qa-storyline-package/index.html",
        "items/qa-storyline-package/preview/story.html",
        "items/qa-storyline-package/source/qa-reference.story",
        "items/qa-prompt-framework/index.html",
    ]
    for relative in expected:
        expect((site / relative).exists(), f"Public artifact is missing {relative}")

    for forbidden in ("library-manager", "scripts", "docs", "templates", ".github", "README.md"):
        expect(not (site / forbidden).exists(), f"Private/repository-only path was deployed: {forbidden}")

    homepage = (site / "index.html").read_text(encoding="utf-8")
    theme = (site / "css" / "public-lab-theme.css").read_text(encoding="utf-8")
    expect('name="viewport"' in homepage, "Public homepage is missing its mobile viewport")
    expect("data-public-guide-open" in homepage, "Public Guide button is missing")
    expect("../assets/site/reeder-design-favicon.svg" in homepage, "Public favicon is missing")
    expect("@media (max-width: 680px)" in theme, "Public Lab theme is missing its mobile breakpoint")
    script = (site / "js/library.js").read_text()
    expect('const itemRoot = "items/"' in script, "The visitor page must use local item URLs")
    article = (site / "items/qa-branching-interaction/index.html").read_text()
    expect("/id-portfolio-system/library/items/qa-branching-interaction/" in article, "Unexpected item URL")
    expect("127.0.0.1" not in homepage and "localhost" not in homepage, "Public homepage contains a local-only address")


def check_local_publish(sandbox: Path, remote: Path) -> None:
    # The only allowed Git transport for this test is a new, temporary local directory.
    sys.path.insert(0, str(sandbox / "library-manager"))
    try:
        import workspace
        with patch.dict(os.environ, {"GIT_ALLOW_PROTOCOL": "file", "GIT_CONFIG_NOSYSTEM": "1",
                                     "GIT_CONFIG_GLOBAL": os.devnull}):
            run(sandbox, "git", "remote", "add", "origin", str(remote))
            first = workspace.release_review(sandbox)
            sample = sandbox / "items/qa-prompt-framework/source/prompt.md"
            expect(sample.relative_to(sandbox).as_posix() in first.get("paths", []), "Source missing from review")
            sample.write_text("Fictional revised content", encoding="utf-8")
            stale = workspace.publish(sandbox, first["token"])
            expect(not stale["ok"] and "changed since review" in stale["message"], str(stale))
            current = workspace.release_review(sandbox)
            result = workspace.publish(sandbox, current["token"])
            expect(result["ok"], str(result))
            actual = subprocess.check_output(["git", "rev-parse", "main"], cwd=remote)
            expected = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=sandbox)
            expect(actual == expected, "Local test remote missing reviewed commit")
            run(sandbox, sys.executable, "scripts/build-public-site.py", "--check")
            (sandbox.parent / "portfolio/index.html").write_text("unrelated test change")
            expect("error" in workspace.release_review(sandbox), "Unrelated change was accepted")
    finally:
        sys.path.pop(0)


def main() -> int:
    workflow = (ROOT.parent / ".github" / "workflows" / "deploy-pages.yml")
    expect(workflow.is_file(), "GitHub Pages deployment workflow is missing")
    workflow_text = workflow.read_text(encoding="utf-8")
    for token in (
        "actions/configure-pages@v5",
        "actions/upload-pages-artifact@v4",
        "actions/deploy-pages@v4",
        "pages: write",
        "id-token: write",
        "github-pages",
        "scripts/build-portfolio.py",
    ):
        expect(token in workflow_text, f"Pages deployment workflow is missing {token}")

    with tempfile.TemporaryDirectory(prefix="content-lab-release-") as temp:
        temp_root = Path(temp)
        project = temp_root / "repo"
        sandbox = project / "content-library"
        # Only reusable tooling and synthetic files enter this temporary Git repository.
        for name in ("scripts", "library-manager", "tests"):
            shutil.copytree(ROOT / name, sandbox / name,
                            ignore=shutil.ignore_patterns(".env*", ".runtime", "__pycache__", "*.pyc", ".venv"))
        (sandbox / "library-data").mkdir()
        shutil.copyfile(ROOT / "library-data/options.json", sandbox / "library-data/options.json")
        (sandbox / "items").mkdir()
        (sandbox / "items/.gitkeep").touch()
        write_json(sandbox / "library-data/items.json", [])
        write_json(sandbox / "library-data/public-files.json", {})
        (project / "scripts").mkdir()
        for name in ("build-portfolio.py", "library_catalog.py"):
            shutil.copyfile(ROOT.parent / "scripts" / name, project / "scripts" / name)
        shutil.copytree(ROOT.parent / "portfolio/library", project / "portfolio/library")
        (project / "portfolio/assets/site").mkdir(parents=True)
        shutil.copyfile(ROOT.parent / "portfolio/assets/site/reeder-design-favicon.svg",
                        project / "portfolio/assets/site/reeder-design-favicon.svg")
        (project / "portfolio/index.html").write_text("Synthetic site")
        (project / ".gitignore").write_text("__pycache__/\n*.pyc\n")
        remote = temp_root / "fixture.git"
        run(project, "git", "init", "--initial-branch=main")
        run(project, "git", "config", "user.email", "test@example.invalid")
        run(project, "git", "config", "user.name", "Local fixture")
        run(project, "git", "add", "--", "content-library", "scripts", "portfolio", ".gitignore")
        run(project, "git", "commit", "-m", "Initial fixture")
        run(project, "git", "clone", "--bare", "--no-hardlinks", ".", str(remote))
        add_reference_fixtures(sandbox)
        (sandbox / "items" / ".gitkeep").touch()

        run(sandbox, sys.executable, "scripts/validate-library.py")
        run(sandbox, sys.executable, "scripts/build-library.py")
        run(sandbox, sys.executable, "scripts/build-library.py", "--check")
        run(sandbox, sys.executable, "scripts/validate-item-pages.py")

        site = temp_root / "public-site" / "library"
        builder = [sys.executable, "scripts/build-public-site.py"]
        # Isolated synthetic files only. A real release requires human review.
        def must_refuse(*args):
            result = subprocess.run([*builder, *args], cwd=sandbox, capture_output=True, text=True)
            expect(result.returncode != 0, f"Unexpected success: {args}")

        must_refuse("--output", str(site))
        expect(not site.exists(), "Unreviewed files were exported")
        check_local_publish(sandbox, remote)
        (sandbox / "library-data/private-notes.txt").write_text("private test")
        (sandbox / "assets/site").mkdir(parents=True)
        (sandbox / "assets/site/draft.txt").write_text("private test")
        catalog = temp_root / "visitor"
        run(sandbox, *builder, "--portfolio-catalog", str(catalog))
        expect({p.relative_to(catalog).as_posix() for p in catalog.rglob("*") if p.is_file()}
               == {"library-data/items.json", "library-data/options.json"}, "Unexpected portfolio files")
        run(project, sys.executable, "scripts/build-portfolio.py", "--output", str(site.parent))
        expect(not (site.parent / "content-library").exists(), "Authoring workspace leaked")
        expect((site / "library-data/items.json").read_bytes() == (catalog / "library-data/items.json").read_bytes(),
               "The assembled portfolio does not contain the reviewed catalog")
        validate_public_artifact(site)
        cards = json.loads((catalog / "library-data/items.json").read_text(encoding="utf-8"))
        expect(len(cards) == 3 and all("preview_type" not in item for item in cards), "Unexpected card data")
        expect(set(json.loads((catalog / "library-data/options.json").read_text())) == {"content_types"},
               "Manager-only options were exported")
        for path in ("assets/site/draft.txt", "library-data/private-notes.txt", "library-data/public-files.json",
                     "items/qa-storyline-package/item.json"):
            expect(not (site / path).exists(), f"Leaked {path}")
        (site / "sentinel").write_text("keep")
        must_refuse("--output", str(site))
        expect((site / "sentinel").read_text() == "keep", "Overwrote prior output")
        (sandbox / "items/qa-storyline-package/source/qa-reference.story").write_text("edited")
        must_refuse("--check")
        (sandbox / "items/qa-storyline-package/preview/link").symlink_to(sandbox / "README.md")
        must_refuse("--review")

    print("PASS: Local test remote accepted the reviewed files and rejected stale approval")
    print("PASS: Phase 8 Pages workflow contract")
    print("PASS: Phase 8 public artifact excludes Library Manager and repository internals")
    print("PASS: Phase 8 responsive/public Guide/favicon release contract")
    print("PASS: V1 reference fixtures — HTML/JS, Storyline packaging + published preview, and prompt/text")
    print("NOTE: The .story QA fixture validates packaging only; Articulate binary integrity requires a real authored .story file.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
