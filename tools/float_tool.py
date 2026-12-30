"""Boom float for tools that do not cut (the rock claw): python tools/float_tool.py <step script> ...   (in place, once)

The float let go of the boom only once machine.cut_force() said the tool touched the ground, which reads 0 for a tool with no cutting
body, so the boom went on pushing the machine up. Now the cylinder's own load tells it too: well off what it held in the air for 0.1 s."""
import sys
def once(t, a, b):
    assert t.count(a) == 1, (t.count(a), a)
    return t.replace(a, b)
for p in sys.argv[1:]:
    t = open(p, encoding="utf-8").read().replace("\r\n", "\n")
    t = once(t, "local fpMeterT = 0.0\n", "local fpMeterT = 0.0\nlocal fpOff, fpDown = 0.0, false   -- how long the load has been off its air load; the ground has the arm\n")
    t = once(t, """            if not touching and fpMeterT > 0.1 then
                fpAir = if fpAir then fpAir + (load - fpAir) * math.min(1, dt * 5) else load
            end
            local carried = touching and fpAir ~= nil and fpAir > 0.001
                and (load < FP_GROUND * fpAir or load > FP_PUSH * fpAir)
            if carried or speed > FP_METER_OUT * target then fpMeter = false end   -- the ground has it: float
        elseif speed < (if touching then FP_SINK else 1) * target then
            fpMeter = true                                    -- falling faster than asked: meter it
            fpMeterT = 0
        end
""", """            local off = fpAir ~= nil and fpAir > 0.001 and (load < FP_GROUND * fpAir or load > FP_PUSH * fpAir)
            if not touching and fpMeterT > 0.1 and not off then
                fpAir = if fpAir then fpAir + (load - fpAir) * math.min(1, dt * 5) else load
            end
            -- a tool with no cutting edge, the rock claw, never reads as touching: a load that stays off its air load tells it
            fpOff = if off and fpMeterT > 0.3 then fpOff + (if load > FP_PUSH * fpAir then 2 * dt else dt) else 0
            if off and touching or fpOff > 0.1 or speed > FP_METER_OUT * target then fpMeter, fpDown = false, true end   -- the ground has it: float
        elseif speed < (if touching or fpDown then FP_SINK else 1) * target then
            fpMeter, fpDown = true, false                     -- falling faster than asked: meter it
            fpMeterT, fpOff = 0, 0
        end
""")
    t = once(t, """        fpMeter = false
        fpAir = nil
        if fpHold and fpHold:engaged() then
""", """        fpMeter = false
        fpAir = nil
        if fpDown then fpCHold, fpDown = false, false end     -- let go of while the ground has the arm: it stays afloat
        if fpHold and fpHold:engaged() then
""")
    t = once(t, """        fpMeter = false
        fpAir = nil
        fpCHold, fpCT, fpCRef = true, 0, nil                      -- centred next, it starts held
""", """        fpMeter, fpDown = false, false
        fpAir = nil
        fpCHold, fpCT, fpCRef = true, 0, nil                      -- centred next, it starts held
""")
    open(p, "w", encoding="utf-8", newline="\n").write(t)
    print(p, "ok")
