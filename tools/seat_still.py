"""The excavator's seat without its bounce: python tools/seat_still.py <item .toml>...   (in place, once)

A sprung seat moves the driver's eye up to `travel` on the cab's heave. On these big arms every stop of the bucket rocks the house, and
the eye bobbed 2 to 3 cm against the cab, which looks like the cab shaking. The spring's row stays, with no travel, since the drawn
driver has to sit on the seat's part.
"""
import sys, tomllib

OLD, NEW = "spring = { hz = 1.6, damping = 0.35, travel = 0.03 }", "spring = { hz = 1.6, damping = 0.35, travel = 0 }"
for p in sys.argv[1:]:
    t = open(p, encoding="utf-8", newline="").read()
    assert t.count(OLD) == 1, p
    t = t.replace(OLD, NEW)
    assert tomllib.loads(t)["seat"][0]["spring"]["travel"] == 0
    open(p, "w", encoding="utf-8", newline="").write(t)
    print(p, "seat still")
