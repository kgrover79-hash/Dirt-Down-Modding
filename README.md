# Dirt Town Modding: Big Dig machines

Three machine mods for the Steam game Dirt Town (mod format 2), in CAT yellow:

| Mod | Folder | Shop items |
|---|---|---|
| Big Dig 395 (CAT Yellow) | `mods/bigdig395` | GP Bucket, Mass Excavation |
| Big Dig D11 (CAT Yellow) | `mods/bigdig_d11` | U Blade, U Blade with 915 mm Tracks, CD Carrydozer Blade |
| Big Dig 988 (CAT Yellow) | `mods/bigdig988` | Rock Bucket, High Capacity Bucket |

## Credits

- **Big Dig 395 and Big Dig D11 models:** Roughneck Modding Crew (RMC). The D11 model is by PeteyJ of
  RMC. Used with RMC's permission.
- **Big Dig 988 model:** from the "CAT 988 V19" personal conversion.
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
