# RGC Shop: status chip above the game's machine card

The RGC chip (`[RGC] ON THE CLOCK  0:42:10  $210`) is drawn 18 px up from the bottom-left corner. That is where
the game shows its machine card (name, RANGE, speed), so the chip covers the card.

With this fix, `DrawChip()` looks for the game's own window in the bottom-left corner every frame and draws the chip
8 px above it. With no card on screen (on foot), the chip goes back to the corner. The first time it finds the card,
it writes one line to `mods\modloader.log`:

    chip: sits over the game's corner window '<name>' (x0,y0 to x1,y1)

- `rgc_shop.original.cpp`: RGC Shop 2.3 source as received (`mods\rgc_shop\docs\rgc_shop.cpp`).
- `rgc_shop.cpp`: the same source with the fix.
- `chip_fix.diff`: only the change (one new function, `CornerCardTop`, and the chip's position in `DrawChip`).

Not built or tested. Building needs MinGW-w64, the loader SDK and `rgc_salt.h`, which is not in the shipped mod. If the
chip doesn't move and the log line above never appears, the card is not an ImGui window. The fallback is then to lift
the chip by a fixed amount while seated.
