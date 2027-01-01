# paver_walk.sh <mod folder>...: the walk surface of the small pavers. Their road wheels are tiny pins the official tool does not know,
# so it fits a copy without the rig's rows.
T=$(mktemp -d)
for m in "$@"; do (
  n=$(basename "$m"); cp -r "$m" "$T/$n"; for r in "$T/$n"/*_rig.toml; do echo "# none" > "$r"; done
  uv run "C:/AI Work/reference/dirt_town_mods_zip_20261228/tools/mod_walk.py" "$T/$n" --skip "^(shoe_|ps_|pi_|gauge_|hubpin_|auger_|wall_(beam|car)|guide_|cab_)" 2>&1 < /dev/null | tail -2
  cp "$T/$n"/*.walk.toml "$m"/ ) &
done; wait
rm -r "$T"
