"""A steadier 988 (user, 2026-12-31: "I've had comments that it is tippy"): 4 t more counterweight low at the back
(z -4.4) and the weight of both halves 0.2 m under the hubs (the game's own loader has it at the hubs).

Usage: python tools/steady_988.py <988 mod folder>   (in place, once, after highlift_988.py)
"""
import os
import sys

p = os.path.join(sys.argv[1], "bigdig988.toml")
t = open(p, encoding="utf-8", newline="").read()
for a, b in [
    ("mass = 29847            # with the high-lift arms' counterweight, tools/highlift_988.py\ncenter_of_mass = [0.000, 0.200, -1.955]",
     "mass = 33847            # with the high-lift arms' counterweight and 4 t more, tools/steady_988.py\ncenter_of_mass = [0.000, -0.200, -2.244]"),
    ("mass = 12001\ncenter_of_mass = [0, 0.25, 1.3]", "mass = 12001\ncenter_of_mass = [0, -0.2, 1.3]"),
]:
    if "\r\n" in t:
        a, b = a.replace("\n", "\r\n"), b.replace("\n", "\r\n")
    assert t.count(a) == 1, a
    t = t.replace(a, b)
open(p, "w", encoding="utf-8", newline="").write(t)
print("988: rear 33847 kg, both halves' weight 0.2 m under the hubs")
