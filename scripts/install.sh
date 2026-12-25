#!/usr/bin/env bash
# Puts this checkout's OpenMap/ into WoW Forever's AddOns folder as it is now, uncommitted changes too,
# without retail's files (as tools/package/build.py leaves them out of Forever's zip). Run it after every build.
#
# usage: scripts/install.sh [AddOns folder]
#   the folder is asked for once: it's remembered in .addons-dir (not committed)
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
saved="$root/.addons-dir"

if [ $# -gt 0 ]; then
	addons=$1
elif [ -f "$saved" ]; then
	addons=$(<"$saved")
else
	echo "usage: scripts/install.sh <WoW Forever's Interface/AddOns folder>" >&2
	exit 1
fi

if [ -z "$addons" ] || [ ! -d "$addons" ]; then
	echo "no such folder: $addons" >&2
	exit 1
fi
addons=$(cd "$addons" && pwd)
dest="$addons/OpenMap"

# (what's in it is replaced: only a folder that is OpenMap's, and never through a link, back into a checkout)
if [ -L "$dest" ]; then
	echo "$dest is a link: remove it first" >&2
	exit 1
fi
if [ -e "$dest" ] && [ ! -f "$dest/OpenMap.toc" ]; then
	echo "$dest isn't OpenMap's (no OpenMap.toc): left alone" >&2
	exit 1
fi

rsync -a --delete --delete-excluded \
	--exclude=/OpenMap_Mainline.toc --exclude=/Data/Retail/ --exclude=/Media/Textures/Retail/ \
	"$root/OpenMap/" "$dest/"

printf '%s\n' "$addons" > "$saved"
echo "installed $(git -C "$root" describe --tags --always --dirty 2>/dev/null || echo OpenMap) in $dest"
echo "/reload for changed Lua; restart the game for new files or textures"
