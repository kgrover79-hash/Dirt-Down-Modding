# build_pavers.sh <new folder>: the three concrete pavers, and the bases of their fuel versions, from the big paver
cd "/c/AI Work"; O=$1; [ -e "$O" ] && { echo "$O is there"; exit 1; }; mkdir -p "$O/fuelbase" "$O/plain"
for p in ":mods_track9/concrete_paver" "fuelbase/:fuel_test33/base/concrete_paver"; do (
  D="$O/${p%%:*}"; B=${p#*:}
  cp -r "$B" "$D/concrete_paver"
  python tools/paver_narrow.py "$B" "$D/concrete_paver_narrow" && python tools/paver_wall.py "$D/concrete_paver_narrow" "$D/concrete_wall_paver" &&
  python tools/paver_legs.py "$D"/concrete_paver "$D"/concrete_paver_narrow "$D"/concrete_wall_paver ) & done; wait
rmdir "$O/plain"
