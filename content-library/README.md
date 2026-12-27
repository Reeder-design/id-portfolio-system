# Content Library

This folder contains the local [Library Manager](library-manager/README.md), content records, item files, templates and validation scripts. The public [Learning Content Lab](https://reeder-design.github.io/id-portfolio-system/library/) shares the portfolio's checkout and deployment.

## Edit and review

1. From the portfolio root, activate the portfolio Python environment. Install both managers' dependencies with `python -m pip install -r portfolio-manager/requirements.txt -r content-library/library-manager/requirements.txt`. Optional automatic browser screenshots require `python -m playwright install chromium`.
2. Start `python content-library/library-manager/app.py`. Open the loopback address on port 5056. The existing Library Manager login remains separate from the portfolio login.
3. Use Add Item or Edit. Preview the result locally. Use approved public material only. This repository is public, including source files that GitHub Pages omits.
4. Open Review & Publish. Check the proposed files, download rights and public text. Resolve any unrelated Git edits separately. Only an authorized owner on a synchronized main branch should use the publish button. It commits and pushes approved item changes to this repository and triggers the portfolio deployment.

## How it ships

The source catalog is `library-data/items.json`. The approval list at `library-data/public-files.json` tracks reviewed contents. Each changed file requires a fresh review. Do not auto-approve files. The public interface and styling live in `portfolio/library/` at the repository root. The two empty catalog fixtures beside that interface support layout checks only. The Pages build generates the real visitor JSON from reviewed items. It includes item pages, approved source downloads, previews and supporting assets. No second repository or manual catalog import is needed.

Run `python scripts/check-integrated-library.py` from the portfolio root to check local accounts, source validation, the publish safeguards and a synthetic end-to-end deployment. Use [portfolio maintenance](../docs/maintenance-guide.md#refresh-the-content-library) for preview and recovery. The tests use a temporary local Git remote and fictional content.
