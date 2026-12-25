"""Set up a fresh, dedicated Pi Roam directory with oneg MCP and notifications."""
import argparse
import json
from pathlib import Path
import shutil
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("media", type=Path)
parser.add_argument("directory", type=Path, help="New private directory for this Pi server")
args = parser.parse_args()
media = args.media.resolve(strict=True)
root = args.directory.resolve()
home = Path(__file__).resolve().parent
if not media.is_dir() or root == media or media in root.parents or home in root.parents:
    parser.error("Choose a media folder and a separate Pi directory outside the footage and repository")
if root.exists():
    parser.error("Use a new directory. Existing configuration will not be modified.")
root.mkdir(mode=0o700, parents=True)
plugin = root / "plugins" / "oneg"
plugin.mkdir(parents=True)
for name in ("plugin.json", "plugin.ts", "server.ts", "bridge.ts", "README.md", "package.json", "tsconfig.json"):
    shutil.copyfile(home / "roam" / name, plugin / name)
mcp = dict(command=sys.executable, args=[str(home / "agent.py"),str(media)], cwd=str(media))
(root/"mcp.json").write_text(json.dumps({"mcpServers":{"oneg":mcp}},indent=2)+"\n")
# Resolve media in the installed plugin from the same config as the MCP process.
(plugin/"media.ts").write_text("export const media = "+json.dumps(str(media))+";\n")
print("Pi directory",root)
print("Start the dedicated server and create a session. See roam/README.md.")
