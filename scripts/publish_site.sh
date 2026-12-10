#!/bin/sh
# Publish docs/site to the gh-pages branch of the repository, which GitHub Pages serves at
# https://xinrui-jiang.github.io/auditing-the-loop/ . The branch holds one commit with the page only.
set -e
ROOT=$(cd "$(dirname "$0")/.." && pwd)
REMOTE=$(git -C "$ROOT" remote get-url origin)
NAME=$(git -C "$ROOT" config user.name)
EMAIL=$(git -C "$ROOT" config user.email)
TMP=$(mktemp -d)
cp -R "$ROOT/docs/site/." "$TMP/"
touch "$TMP/.nojekyll"
cd "$TMP"
git init -q -b gh-pages
git add -A
git -c user.name="$NAME" -c user.email="$EMAIL" commit -q -m "Publish the project page"
git push -q -f "$REMOTE" gh-pages
rm -rf "$TMP"
echo "published: $(ls "$ROOT/docs/site/videos" | wc -l | tr -d ' ') videos"
