cd "/c/AI Work"; S=$(mktemp -d); P=mods_pack96/bigdig_fuel_pack; export S
(cd tools && python -c "import fuel_build,os; os.chdir('..'); fuel_build.FUEL=os.path.abspath('fuel_test59'); fuel_build.pack('mods_pack96')") || exit 1
python tools/merge_pack.py mods_pack76/bigdig_fuel_pack incoming/oreo_pack_v86_20261230/bigdig_fuel_pack $P || echo "MERGE FAILED"
cp mods_pack95/bigdig_fuel_pack/workshop.toml $P/
bash tools/merge_pavers.sh $P
python tools/planer_keep_depth.py $P/bigdig_planer_step.luau; python tools/planer_hammer_line.py $P; python tools/planer_sell.py $P
for f in concrete_paver_step concrete_paver_render; do sed -i 's/^[ \t]*//;/^--/d' $P/$f.luau; done      # the game takes 65536 bytes a script
