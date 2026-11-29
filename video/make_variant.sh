#!/usr/bin/env bash
# Make a lightweight copy of the project that renders one narration: out/renders/<name>/ with its own
# public/vo, src/data/vo.json and music; heavy folders are symlinked.  make_variant.sh <name> <vo-tag>
set -euo pipefail
cd "$(dirname "$0")"
name=$1; tag=$2; R=out/renders/$name
rm -rf "$R"; mkdir -p "$R/public/music" "$R/out" "$R/music"
cp -r src package.json tsconfig.json remotion.config.ts finish.sh scenes-json.mjs probe.mjs "$R/"
cp music/score.py "$R/music/"
for d in node_modules tts; do ln -s "$PWD/$d" "$R/$d"; done
for d in ui brand; do ln -s "$PWD/public/$d" "$R/public/$d"; done
cp -r "public/vo-$tag" "$R/public/vo"
sed "s#\"vo-$tag/#\"vo/#" "src/data/vo-$tag.json" > "$R/src/data/vo.json"
sed -i 's/--concurrency 16/--concurrency 10/' "$R/finish.sh"
echo "$R"
