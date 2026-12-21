"""Carry Oreo's rgc_service_patch v3 toml rows (hidden service/wear hinges, Refuel label, tune rows) into a 395 toml.
Usage: python merge_oreo_395_toml.py <our toml> <oreo's toml>   (edits ours in place)"""
import re, sys
ours_p, oreo_p = sys.argv[1], sys.argv[2]
ours = open(ours_p, encoding="utf-8").read()
oreo = open(oreo_p, encoding="utf-8").read()
if "service_state" in ours:
    sys.exit("already merged")
blk = re.search(r"(?ms)^# ---- RGC service and wear.*?(?=^\[\[control\]\]\nname = \"refuel\")", oreo).group(0)
anchor = re.search(r'(?ms)^\[\[ram\]\]\nname = "fuel_ram"\n.*?\n\n', ours)
ours = ours[:anchor.end()] + blk + ours[anchor.end():]
ours = ours.replace('label = "Refuel (hold, at the forward station)"', 'label = "Refuel / service (hold; engine off to service)"', 1)
tune = re.search(r"(?ms)^\[tune\]\n(.*?)(?=^# ---- Fuel ----)", oreo).group(1)
ours = ours.replace("[tune]\n# ---- Fuel ----", "[tune]\n" + tune + "# ---- Fuel ----", 1)
rows = "".join(l + "\n" for l in oreo.splitlines() if re.match(r"(pump_m|pumps_only|truck_m) = ", l))
ours = re.sub(r"(?m)^(station_m = .*\n)", lambda m: m.group(1) + rows, ours, count=1)
for k in ("service_state", "wear_state", "service_ram", "wear_ram", "hour_s =", "truck_m =", "pumps_only ="):
    assert k in ours, k
open(ours_p, "w", encoding="utf-8", newline="\n").write(ours)
print("merged", ours_p)
