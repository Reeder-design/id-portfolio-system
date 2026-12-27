"""Check the local visitor catalog or compare a reviewed export before importing."""
from __future__ import annotations

import argparse
import difflib
import json
from pathlib import Path
import re
import subprocess
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "portfolio/library/library-data"
FILES = ("items.json", "options.json")
REQUIRED = {"slug", "title", "summary", "content_type", "format", "library_status", "created"}
OPTIONAL = {"updated", "thumbnail", "thumbnail_icon", "other_label", "portfolio_status"}


def strings(value):
    return isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value)


def validate(folder: Path) -> dict[str, str]:
    documents = {}
    for name in FILES:
        path = folder / name
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Expected a regular local file named {name}")
        documents[name] = path.read_text(encoding="utf-8")
    types = json.loads(documents["options.json"])
    if not isinstance(types, dict) or set(types) != {"content_types"} or not strings(types["content_types"]):
        raise ValueError("Expected just the public content type list")
    items = json.loads(documents["items.json"])
    if not isinstance(items, list):
        raise ValueError("Expected a list of visitor cards")
    seen = set()
    for item in items:
        if not isinstance(item, dict) or item.keys() - REQUIRED - OPTIONAL - {"tags", "tools", "connected_urls"}:
            raise ValueError("Unexpected visitor card fields")
        if not all(isinstance(item.get(k), str) and item[k].strip() for k in REQUIRED | (OPTIONAL & item.keys())):
            raise ValueError("Missing or invalid visitor text")
        slug = item["slug"]
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or slug in seen:
            raise ValueError("Invalid or repeated visitor card address")
        seen.add(slug)
        if not strings(item.get("tags")) or not strings(item.get("tools")):
            raise ValueError("Tags and tools must contain text")
        if "thumbnail" in item:
            image = item["thumbnail"]
            if not image.startswith("assets/") or any(part in {"", ".", ".."} for part in image.split("/")) or any(c in image for c in "\\%?#:"):
                raise ValueError("Expected a local image inside the item's assets folder")
        links = item.get("connected_urls", [])
        if not isinstance(links, list):
            raise ValueError("Expected a list of related links")
        for link in links:
            if not isinstance(link, dict) or set(link) != {"label", "url"} or not strings(list(link.values())):
                raise ValueError("Each related link needs a label and an address")
            url = urlsplit(link["url"])
            if (url.scheme not in {"https", "http"} or not url.hostname or url.username is not None
                    or any(char.isspace() for char in link["url"])):
                raise ValueError("Use a public web address without account details")
    return documents


def compare(folder: Path, apply: bool):
    current = validate(LOCAL)
    incoming = validate(folder.resolve(strict=True) / "library-data")
    changes = [name for name in FILES if current[name] != incoming[name]]
    for name in changes:
        print("".join(difflib.unified_diff(current[name].splitlines(True), incoming[name].splitlines(True),
                                           fromfile=name, tofile=f"reviewed/{name}")))
    if not changes:
        print("Portfolio matches the reviewed catalog.")
        return
    if not apply:
        print("Comparison only. No files changed.")
        return
    relative = [str((LOCAL / name).relative_to(ROOT)) for name in FILES]
    subprocess.run(["git", "ls-files", "--error-unmatch", "--", *relative], cwd=ROOT,
                   check=True, stdout=subprocess.DEVNULL)
    if subprocess.check_output(["git", "status", "--porcelain", "--", *relative], cwd=ROOT):
        raise ValueError("Resolve local catalog edits before importing")
    for name in changes:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=LOCAL, delete=False) as tmp:
            tmp.write(incoming[name])
        Path(tmp.name).replace(LOCAL / name)
    print("Updated the local catalog. Review the diff and run full validation.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-export", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        if args.from_export:
            compare(args.from_export, args.apply)
        elif args.apply:
            parser.error("--apply requires --from-export")
        else:
            validate(LOCAL)
            print("Visitor catalog passed.")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
