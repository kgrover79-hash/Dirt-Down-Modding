-- Big Dig 988 step script (written by tools/build_bigdig988.py; from the CAT 988 V19 bucket_level.luau,
-- whose grade hold and float it keeps). What it does each tick:
--   grade hold and float on the lift, as the source did;
--   the keys: a held key reads a steady half lever on a mod machine, so a steady +-0.5 is ramped to a
--   full lever over KEY_RAMP_S, as the game's own machines ramp a held key; a stick passes as it reads;
--   the bucket by hand: the tilt lever works the curl ram, rackback at RACKBACK_SHARE of the dump's
--   speed (Cat 988K: dump 2.2 s, rackback 4.5 s);
--   the Z bar: the coupler hangs on the coupler_mount gimbal, whose level turn is set to the lift ram's
--   command last in the tick (tools/coupler_988.py), so the bucket keeps its attitude on the front
--   frame through a lift and the tilt lever works that attitude; nothing is solved or corrected.
local liftRam = machine.ram("boom_ram")
local hold = machine.grade("hold")
local curl = machine.ram("curl_ram")
local function clamp(x: number, a: number, b: number): number return math.max(a, math.min(b, x)) end

local RACKBACK_SHARE = 0.489
-- the boom comes down faster than it goes up, its own weight helping: Cat 988K raise 8.0 s, lower 3.5 s,
-- so a lowering lever asks the ram at 8.0 / 3.5 of its rate (the user, 2026-12-14: boom down was slow)
local LOWER_GAIN = 8.0 / 3.5
local KEY_RAMP_S = 0.3
local liftKey, tiltKey = { t = 0 }, { t = 0 }
local function keyed(v: number, st, dt: number): number
    if math.abs(math.abs(v) - 0.5) < 0.002 then
        st.t = math.min(st.t + dt, KEY_RAMP_S)
        return math.sign(v) * (0.5 + 0.5 * st.t / KEY_RAMP_S)
    end
    st.t = 0
    return v
end


-- (tools/coupler_988.py) No solved Z bar: the coupler_mount gimbal's level turn keeps the bucket's
-- attitude through a lift, set at the end of the step script.
local lastErr = 0
local wasHolding = false

function step(dt: number)
    local lift = keyed(machine.lever("lift"), liftKey, dt)
    local tilt = keyed(machine.lever("tilt"), tiltKey, dt)
    local floating = machine.lever("float") > 0
    if floating and lift > 0.08 then
        machine.release("float")
        floating = false
    end
    if math.abs(lift) > 0.08 or math.abs(tilt) > 0.08 or floating then
        hold:let_go()
    end
    local holding = hold:engaged()
    if floating then
        liftRam:float()
    elseif holding then
        local err = hold:error()
        local derivative = wasHolding and (err - lastErr) / math.max(dt, 0.001) or 0
        liftRam:ask(clamp(3.0 * (err + 0.08 * derivative), -1, 1), 1)
        lastErr = err
    else
        liftRam:ask(lift, if lift < 0 then LOWER_GAIN else 1)
    end
    wasHolding = holding
    if math.abs(tilt) > 0.08 then
        curl:ask(if tilt > 0 then tilt * RACKBACK_SHARE else tilt, 1)
    end
end

-- ======================================================================
-- Big Dig 988 on a quick coupler (tools/coupler_988.py, 2026-12-23):
--   return to dig, on its own key: the bucket rolls to flat (its floor level with the front frame) and the boom
--   comes down to dig height, the bucket on the ground; either lever moved past a fifth cancels it;
--   the coupler hangs on the coupler_mount gimbal: its level turn is set to the lift's stroke at the end of the
--   tick (below), so the curl is the bucket's attitude on the front frame and no Z bar is solved.
-- The step above is wrapped here.
-- ======================================================================
local rtdInner = step
local RTD_BOOM = 0.0          -- the boom's angle with the bucket's floor on the ground
local RTD_CANCEL = 0.2
local rtdOn = false
local rtdCurl = machine.ram("curl_ram")
local rtdLift = machine.ram("boom_ram")
local rtdHold = machine.grade("hold")
local function rtdClamp(x: number, a: number, b: number): number return math.max(a, math.min(b, x)) end
local function rtdToast(s: string) pcall(machine.toast, s) end

function step(dt: number)
    if machine.pressed("rtd") then
        rtdOn = not rtdOn
        rtdToast(if rtdOn then "Return to dig" else "Return to dig off")
    end
    if rtdOn and (math.abs(machine.lever("lift")) > RTD_CANCEL or math.abs(machine.lever("tilt")) > RTD_CANCEL) then
        rtdOn = false
    end
    if not rtdOn then
        rtdInner(dt)
        return
    end
    rtdHold:let_go()
    local boom = machine.joint("boom_joint")
    local att = machine.joint("coupler_mount.curl")  -- the bucket's pitch on the front frame, 0 flat
    local eb = RTD_BOOM - boom
    rtdLift:ask(rtdClamp(eb / 4, -1, 1), if eb < 0 then LOWER_GAIN else 1)
    rtdCurl:ask(rtdClamp(-att / 6, -1, 1), 0.75)    -- the tilt at 0.75 of its rate here (user, 2026-12-24)
    if math.abs(eb) < 0.8 and math.abs(att) < 1.5 then
        rtdOn = false
        rtdLift:ask(0, 1)
        rtdCurl:ask(0, 1)
        rtdToast("Ready to dig")
    end
end

-- ======================================================================
-- The Z bar (tools/coupler_988.py, 2026-12-24, the kit loader's): the coupler_mount's level turn set to the lift
-- ram's command, last in the tick, so the coupler keeps its attitude on the front frame through a lift.
-- ======================================================================
local zbarLevel = machine.axis("coupler_mount.level")
local zbarLift = machine.ram("boom_ram")
local zbarInner = step
function step(dt: number)
    zbarInner(dt)
    zbarLevel:set(zbarLift:command())
end
