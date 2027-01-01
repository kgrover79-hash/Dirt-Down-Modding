#!/bin/bash
# The last steps of the 352 and 395, from the working folder that holds repo/ and tools/:  bash tools/build_excavators.sh <new out folder>
# It starts from the two machines after flip_395.py (from repo/sources/bigdig352_v8 and bigdig395_v51) and roof_352.py:
# mods_352q3/bigdig352 and mods_395q3/bigdig395 (the roof tool runs once for bigdig395 and once for bigdig395_mass). Set the versions in mod.toml afterwards.
set -e
B=$1; mkdir "$B"; cp -r mods_352q3/bigdig352 mods_395q3/bigdig395 "$B/"
python tools/breaker.py "$B"
for m in bigdig352/bigdig352 bigdig395/bigdig395 bigdig395/bigdig395_mass; do python tools/dig_page.py "$B/${m%/*}" "${m#*/}"; done
python tools/float_tool.py "$B/bigdig352/bigdig352_step.luau" "$B/bigdig395/bigdig395_step.luau" "$B/bigdig395/bigdig395_mass_step.luau"
for m in bigdig352/bigdig352 bigdig395/bigdig395 bigdig395/bigdig395_mass; do python tools/cab_backs.py "$B/$m"; python tools/cab_hairs.py "$B/$m"; done
E="$B/bigdig352/bigdig352.toml $B/bigdig395/bigdig395.toml $B/bigdig395/bigdig395_mass.toml"
python tools/seat_still.py $E
python tools/cab_follow.py "$B/bigdig352/bigdig352.toml" 0.8 0.65 "$B/bigdig395/bigdig395.toml" 0.95 0.85 "$B/bigdig395/bigdig395_mass.toml" 0.95 0.85
for m in bigdig352 bigdig395; do python tools/body_dirt.py "$B/$m"; done
for m in bigdig352 bigdig395; do uv run reference/dirt_town_mods_zip_20261228/tools/mod_coarse.py "$B/$m"; done     # the far copies: always last
