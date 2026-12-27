"""The same library checks run in branch validation and Portfolio Manager."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "content-library"


def main():
    scripts = [
        "validate-library", "validate-manager-workspace", "validate-item-pages", "validate-manager-auth",
        "validate-phase6-manager", "validate-phase65-manager", "validate-phase7-manager", "validate-phase8-release",
    ]
    for script in scripts:
        subprocess.run([sys.executable, f"scripts/{script}.py"], cwd=LAB, check=True)
    for script in ("build-library", "build-public-site"):
        subprocess.run([sys.executable, f"scripts/{script}.py", "--check"], cwd=LAB, check=True)
    print("Integrated library validation passed.")


if __name__ == "__main__":
    main()
