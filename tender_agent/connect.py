"""Tells Claude Desktop where to find this project. Run it once.

python -m tender_agent.connect            # add the tender agent
python -m tender_agent.connect --remove   # take it out again

Quit Claude Desktop first. It keeps its settings in a file named claude_desktop_config.json. This command adds
one entry to it, leaves everything else as it is, and saves a copy of the old file next to it.
"""

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from .config import ROOT

NAME = "tender-agent"
FILE = "claude_desktop_config.json"


def config_files() -> list[Path]:
    """On Windows there can be two: Claude from the installer or the Microsoft Store may use a private copy
    of the AppData folder. Which one it reads differs, so we write to both."""
    if sys.platform == "win32":
        folders = [Path(os.environ["APPDATA"]) / "Claude"]
        packages = Path(os.environ["LOCALAPPDATA"]) / "Packages"
        folders += [p / "LocalCache" / "Roaming" / "Claude" for p in sorted(packages.glob("Claude_*"))]
    elif sys.platform == "darwin":
        folders = [Path.home() / "Library" / "Application Support" / "Claude"]
    else:
        folders = [Path.home() / ".config" / "Claude"]
    return [folder / FILE for folder in folders]


def entry() -> dict:
    # Claude Desktop does not start us in the project folder, so Python must be told where it is.
    return {"command": sys.executable, "args": ["-m", "tender_agent.server"], "env": {"PYTHONPATH": str(ROOT)}}


def update(path: Path, remove: bool = False) -> bool:
    """Returns True if the file was changed. Raises ValueError if we don't understand it: then we must not touch it."""
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    data = json.loads(text) if text.strip() else {}
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
        raise ValueError("unexpected content")
    servers = dict(data.get("mcpServers", {}))
    if remove:
        servers.pop(NAME, None)
    else:
        servers[NAME] = entry()
    if servers == data.get("mcpServers", {}):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_name(f"{FILE}.backup"))
    path.write_text(json.dumps(data | {"mcpServers": servers}, indent=2, ensure_ascii=False), encoding="utf-8")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Connect Claude Desktop to the tender agent.")
    parser.add_argument("--remove", action="store_true", help="take the tender agent out of Claude Desktop")
    args = parser.parse_args(argv)
    failed = False
    for path in config_files():
        try:
            print(f"{'Changed' if update(path, args.remove) else 'Nothing to change'}: {path}")
        except (ValueError, OSError) as error:
            failed = True
            print(f"Not changed, please look at this file yourself: {path}\n  {error}", file=sys.stderr)
    if failed:
        return 1
    print("Done. Now start Claude Desktop. If it is still open, quit it completely first (tray icon > Quit).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
