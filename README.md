# Dirt Town Modding: Big Dig machines

Machine mods for the Steam game Dirt Town (mod format 2). The main ones:

| Mod | Folder | Shop items |
|---|---|---|
| Big Dig 395 (CAT Yellow) | `mods/bigdig395` | GP Bucket, Mass Excavation |
| Big Dig D11 (CAT Yellow) | `mods/bigdig_d11` | U Blade, U Blade with 915 mm Tracks, CD Carrydozer Blade |
| Big Dig 988 (CAT Yellow) | `mods/bigdig988` | Rock Bucket, High Capacity Bucket |
| Big Dig Fuel Pack | `mods/bigdig_fuel_pack` | 395, 352, 988, cold planer (also one that sells what it cuts), three concrete pavers and D8 root rake, all with fuel |
| Concrete Paver | `mods/concrete_paver` | Slipform paver without fuel. The fuel one is in the fuel pack |
| Concrete Paver 2.7 m | `mods/concrete_paver_narrow` | 2.7 m wide, tracks inside the slab |
| Concrete Wall Paver | `mods/concrete_wall_paver` | Walls 0.25 to 1 m wide and up to 3 m high, off either side |
| RGC Skip Hoist Hopper | `mods/bigdig_storage_bin` | Retired (Oreo is making a new one). Sell point that also loads trucks. Needs the mod loader and the tracked_crusher_rocks code mod |
| Big Dig D8 Root Rake | `mods/bigdig_d8_rake` | D8 with a root rake. Also in the fuel pack: use one or the other |

## Credits

- **Big Dig 395 and Big Dig D11 models:** Roughneck Modding Crew (RMC). The D11 model is by PeteyJ of
  RMC. Used with RMC's permission.
- **Big Dig 988 model:** from the "CAT 988 V19" personal conversion.
- **D8 dozer:** Oreo / Realistic Gaming Crew (RGC), used with permission; root rake by Big Dig. Track sound credits
  are in `mods/bigdig_d8_rake/CREDITS.txt`.
- **Concrete Paver:** RGC. **Fuel, service and wear system:** Oreo / RGC.
- **Setup:** the rigs, specs, scripts and the "Powered by AI" badges were added for these mods. Figures
  come from Cat's spec sheets.

Caterpillar, CAT and the machine model names are trademarks of Caterpillar Inc. These are fan mods,
not affiliated with or endorsed by Caterpillar.

## Install

Copy each folder under `mods/` into `%APPDATA%\Dirt Town\<your Steam account number>\mods\`. Then
press Reload on the game's Mods page, or restart the game.

## Tools

`tools/` holds the Python scripts used to build the mods. They need numpy and Pillow, and they read
source files that are not in this repo: the original mod packages and the game's modding kit.

- `build_bigdig395.py`, `build_bigdig_d11.py`, `build_bigdig988.py` build each machine from its source.
- `merge_cat_yellow.py` lays the CAT yellow editions over those builds.
- `repaint.py`, `reshape_blade.py`, `split_lift_cylinders.py`, `weld_mesh.py` and `simplify_part.py`
  edit the `.mesh` models. The game takes at most 16 MB per `.mesh`.
- `render_shop.py` draws the shop pictures.
- `build_d8_rake.py` makes the D8 root rake from an installed copy of RGC's D8 fuel dozer.
- `flip_395.py` puts the 352 and 395 on the quick-switch coupler that also flips the bucket; `roof_352.py` gives the 352 its glass roof.
- `breaker.py`, `dig_page.py`, `cab_backs.py` and `cab_hairs.py` add the hydraulic breakers and the cab's dig display, and close
  the see-through gaps in the cab. `build_excavators.sh` runs them in order.
- `forks_988.py` and `highlift_988.py` make the 988's pallet forks and high-lift arms.
- `fuel_build.py` puts the fuel system in `fuel/` into the machines. `--pack` makes the fuel pack from `fuel/pack.toml`.
- `merge_pack.py` then lays Oreo's field care on the pack. From v88 on: base = the v84 pack in commit `e28b857`, theirs = that pack with `sources/oreo_fieldcare_v86` copied over it.
  It expects this repo in a folder named `repo`, with `tools/`, `fuel/` and the modding kit beside it.
- `build_pavers.sh` makes the 2.7 m and wall pavers and gives all three their lifting legs (`paver_narrow.py`, `paver_wall.py`, `paver_legs.py`). Its
  two inputs are the big paver v44 and its fuel base, both in commit `618a3a7`. `paver_walk.sh` refits the walk surfaces after it.
- `build_pack.sh` is how v96 was built, step by step. Its folder names are those of the work folder.
- **Cab shake:** each `Part:show` that changes how many parts are drawn makes the whole cab twitch for a frame (proven 1 January 2027,
  `shake_test6.py`). In anything seen from a cab, slide unused parts behind a face instead, as `dig_page.py` does.
- **Ground:** a square holds 4 layers at most. A fill on a full one only thickens what is on top, so concrete on dumped ground needs the
  ground dug out and filled in the same tick (`paver_wall.py`, `swap`).
