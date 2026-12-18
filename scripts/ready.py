"""Exit successfully if this virtual environment already satisfies the tested pins."""

from importlib.metadata import version, PackageNotFoundError
from pathlib import Path
import subprocess
import sys

if sys.version_info[:2] != (3, 12):
    print("Reference interpreter is CPython 3.12. See README.md.")
    raise SystemExit(1)
for line in (
    (Path(__file__).resolve().parents[1] / "requirements.txt").read_text().splitlines()
):
    if "==" not in line:
        continue
    name, pin = line.split("==")
    try:
        if version(name) != pin:
            raise SystemExit(1)
    except PackageNotFoundError:
        raise SystemExit(1)

check = subprocess.run([sys.executable, "-m", "pip", "check"], check=False)
if check.returncode != 0:
    raise SystemExit(check.returncode)
