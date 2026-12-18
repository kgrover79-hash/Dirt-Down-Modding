-- Big Dig 988 step script (written by tools/build_bigdig988.py; from the CAT 988 V19 bucket_level.luau,
-- whose grade hold and float it keeps). What it does each tick:
--   grade hold and float on the lift, as the source did;
--   the keys: a held key reads a steady half lever on a mod machine, so a steady +-0.5 is ramped to a
--   full lever over KEY_RAMP_S, as the game's own machines ramp a held key; a stick passes as it reads;
--   the bucket by hand: the tilt lever works the curl ram, rackback at RACKBACK_SHARE of the dump's
--   speed (Cat 988K: dump 2.2 s, rackback 4.5 s);
--   the Z bar: with the tilt lever at rest the tilt cylinder holds its length, as its oil does, and the
--   bucket goes where the linkage puts it: each tick the curl at which the cylinder is that long at the
--   boom's angle is solved and the curl ram driven there. Through a lift the linkage keeps the bucket
--   within about 8 degrees of level, and the drawn cylinder does not stretch.
local liftRam = machine.ram("boom_ram")
local hold = machine.grade("hold")
local curl = machine.ram("curl_ram")
local lo, hi = machine.joint_range("curl_joint")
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

-- The Z bar in the model's frame (z forward, y up), the boom down: the boom's pivot A, the tilt
-- cylinder's frame pin C, the rocker's pivot S on the boom, its cylinder pin E and its link pin J,
-- the bucket's pin B and the link's pin K on the bucket.
local AZ, AY = 0.8600, 1.6800
local CZ, CY = 1.2000, 1.5000
local SZ, SY = 3.4700, 0.7600
local EZ, EY = 3.6000, 1.8600
local JZ, JY = 3.2000, -0.3300
local BZ, BY = 4.5700, -0.5600
local KZ, KY = 4.4500, -0.1700
local LINK_S = math.sqrt((JZ - SZ) ^ 2 + (JY - SY) ^ 2)
local LINK_M = math.sqrt((KZ - JZ) ^ 2 + (KY - JY) ^ 2)
local REST = math.atan2(JY - SY, JZ - SZ)

local function turn(z: number, y: number, oz: number, oy: number, a: number): (number, number)
    local c, s = math.cos(a), math.sin(a)
    local dz, dy = z - oz, y - oy
    return oz + dz * c - dy * s, oy + dz * s + dy * c
end
-- the rocker's turn on the boom at a curl (the mod's render script's four-bar, the same branch)
local function rockerTurn(curlDeg: number): number
    local kz, ky = turn(KZ, KY, BZ, BY, math.rad(curlDeg))
    local z, y = kz - SZ, ky - SY
    local d = math.sqrt(z * z + y * y)
    if d < 1e-4 then return 0 end
    local m = (LINK_S * LINK_S - LINK_M * LINK_M + d * d) / (2 * d)
    local h = -math.sqrt(math.max(0, LINK_S * LINK_S - m * m))
    local jz, jy = (m * z - h * y) / d, (m * y + h * z) / d
    return math.atan2(jy, jz) - REST
end
local function cylLength(curlDeg: number, boomDeg: number): number
    local ez, ey = turn(EZ, EY, SZ, SY, rockerTurn(curlDeg))
    ez, ey = turn(ez, ey, AZ, AY, math.rad(boomDeg))
    return math.sqrt((ez - CZ) ^ 2 + (ey - CY) ^ 2)
end
-- the curl near `from` at which the cylinder is `len` long at this boom angle (Newton's steps)
local function curlFor(len: number, boomDeg: number, from: number): number
    local c = from
    for _ = 1, 6 do
        local f = cylLength(c, boomDeg) - len
        local d = (cylLength(c + 0.05, boomDeg) - cylLength(c - 0.05, boomDeg)) / 0.1
        if math.abs(d) < 1e-6 then break end
        c = clamp(c - f / d, lo, hi)
        if math.abs(f) < 1e-5 then break end
    end
    return c
end

local held: number? = nil      -- the tilt cylinder's length the Z bar holds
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
    local boom = machine.joint("boom_joint")
    local bucket = machine.joint("curl_joint")

    if math.abs(tilt) > 0.08 then
        curl:ask(if tilt > 0 then tilt * RACKBACK_SHARE else tilt, 1)
        held = nil              -- the cylinder's new length is held once the lever is let go
        return
    end
    if held == nil then held = cylLength(bucket, boom) end
    local desired = curlFor(held :: number, boom, bucket)
    local err = desired - bucket
    local rate = math.max(curl:rate(), 0.01)
    curl:ask(if math.abs(err) > 0.12 then clamp(err / (rate * 0.12), -1, 1) else 0, 1)
end

-- ======================================================================
-- Fuel (multiplayer-safe), added after the machine's own step script above, which is
-- unchanged: the step it defines last is wrapped here.
--
-- The level lives in the hidden hinge "fuel_level" (-88 deg empty, +88 full): the game
-- saves every hinge and sends it to every player, so the level survives saves, joins
-- and a change of driver. This script keeps a litre count, starts it from the hinge and
-- moves the hinge to match (the pump moves it only while the engine runs, which is the
-- only time the level changes). Empty: the engine stalls (with the fuel_stall code mod,
-- below), and the work hydraulics lock either way.
-- With tune.fuel_log on, a line goes to modloader.log every 10 s while the level
-- changes, and on every refuel, empty tank and first reading.
-- ======================================================================
local FUEL_LABEL = "Big Dig 988"
local FUEL_EMPTY_DEG, FUEL_FULL_DEG = -88, 88
local fuelRam = machine.ram("fuel_ram")
local fuelBody = machine.body("rear")
local fuelLock = {}
for _, n in { "boom_ram", "curl_ram" } do
    local ok, r = pcall(machine.ram, n)
    if ok then table.insert(fuelLock, r) end
end
local fuelL: number? = nil
local fuelWarn = 100
local fuelWasSeated = false
local fuelRefuelling = false
local fuelWasHolding = false
local fuelStationCheck = 0
local fuelNearStation = false
local fuelLogWait = 0
local fuelLogged = -1
local fuelLph = 0

local function fuelLog(text: string)
    if tune.fuel_log >= 0.5 and loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "fuel " .. FUEL_LABEL .. ": " .. text)
    end
end

local function fuelLitresAt(deg: number): number
    local share = (deg - FUEL_EMPTY_DEG) / (FUEL_FULL_DEG - FUEL_EMPTY_DEG)
    return math.clamp(share, 0, 1) * tune.tank_l
end

local function fuelDegFor(l: number): number
    return FUEL_EMPTY_DEG + (FUEL_FULL_DEG - FUEL_EMPTY_DEG) * math.clamp(l / tune.tank_l, 0, 1)
end

local function fuelPct(l: number): number
    return math.floor(100 * l / tune.tank_l + 0.5)
end

local function fuelAtStation(dt: number): boolean
    if world == nil or world.nearest == nil then
        return tune.refuel_anywhere_without_loader >= 0.5
    end
    fuelStationCheck -= dt
    if fuelStationCheck <= 0 then
        fuelStationCheck = 0.5
        local ok, name, dist = pcall(world.nearest, fuelBody:position(), "forward_station")
        fuelNearStation = ok and name ~= nil and dist ~= nil and dist <= tune.station_m
    end
    return fuelNearStation
end


-- Engine stall, with the fuel_stall code mod (mods\fuel_stall next to dirttown.exe, and
-- extended luau = true): empty, the engine stalls the way the game stalls a flooded one,
-- on every player's game, and stays off till there is fuel. Refuel works with it off:
-- hold Refuel at the station, or anywhere for tune.can_s seconds to pour a jerry can of
-- tune.can_l litres. Let go and the engine cranks again. Without that mod the work
-- hydraulics lock instead, as before.
local fuelNative = loader ~= nil and loader.fuel_stall ~= nil
local fuelStalled = false
local fuelCanHeld = 0
local fuelCanDone = false

-- Refuel held by the driver: the Refuel control while the engine runs; with it off that
-- control reads 0, so the fuel_stall mod's refuel key, on the driver's own game only.
local function fuelRefuelHeld(engine: boolean, seated: boolean, pos): boolean
    if not seated then return false end
    if engine then return machine.lever("refuel") > 0.5 end
    if not fuelNative or loader.fuel_key == nil or loader.controlled == nil or loader.player_pos == nil then
        return false
    end
    local okc, driving = pcall(loader.controlled)
    if not okc or driving == nil then return false end
    local okp, me = pcall(loader.player_pos)
    if not okp or me == nil or (me.x - pos.x) ^ 2 + (me.y - pos.y) ^ 2 + (me.z - pos.z) ^ 2 > 144 then
        return false
    end
    local ok, down = pcall(loader.fuel_key)
    return ok and down == true
end

-- Hold the engine off while the tank is empty; crank it once there is fuel and Refuel is
-- let go. Returns the litres after any jerry can.
local function fuelStallStep(litres: number, engine: boolean, holding: boolean, atStation: boolean,
                             dt: number, say: (string) -> ()): number
    if not fuelNative then return litres end
    -- the jerry can: engine stalled, away from the station
    if fuelStalled and not engine and holding and not atStation and litres < tune.tank_l then
        if not fuelCanDone then
            if fuelCanHeld == 0 then say("Pouring the jerry can...") end
            fuelCanHeld += dt
            if fuelCanHeld >= tune.can_s then
                local add = math.min(tune.can_l, tune.tank_l - litres)
                litres += add
                fuelCanDone = true
                say(string.format("Jerry can: +%d L. Let go to start", math.floor(add + 0.5)))
                fuelLog(string.format("jerry can: +%.1f L, now %.1f L", add, litres))
            end
        end
    else
        if fuelCanHeld > 0 and not fuelCanDone and holding == false and fuelStalled then
            say("Hold Refuel longer to pour the can")
        end
        fuelCanHeld = 0
        if not holding then fuelCanDone = false end
    end
    if litres <= 0 then
        local ok, done = pcall(loader.fuel_stall, true)
        if ok and done == true and not fuelStalled then
            fuelStalled = true
            fuelLog("empty: engine stalled")
        end
    elseif fuelStalled then
        if engine then
            fuelStalled = false
            fuelLog(string.format("engine running again on %.1f L", litres))
        elseif not holding then
            pcall(loader.fuel_stall, false)
        end
    end
    return litres
end

local function fuelStep(dt: number)
    if fuelL == nil then
        local l = fuelLitresAt(machine.joint("fuel_level") or FUEL_FULL_DEG)
        fuelL = l
        local p = fuelPct(l)
        fuelWarn = if l <= 0 then 0 elseif p <= 10 then 10 elseif p <= 25 then 25 else 100
        fuelLog(string.format("read %.1f of %d L (%d%%) from the tank hinge", l, tune.tank_l, p))
    end
    local litres = fuelL :: number
    local engine = machine.running()
    local seated = machine.occupied()

    -- Burn: idle to full by how hard the engine works.
    fuelLph = 0
    if engine and litres > 0 then
        fuelLph = (tune.idle_lph + (tune.full_lph - tune.idle_lph) * machine.load()) * tune.burn_x
        litres = math.max(0, litres - fuelLph * dt / 3600)
        if litres <= 0 then fuelLog("empty: work hydraulics locked") end
    end

    -- Refuel: standing still, at a forward station, holding Refuel (engine running, or
    -- stalled with the fuel_stall mod).
    local holding = fuelRefuelHeld(engine, seated, fuelBody:position())
    if holding and not fuelWasHolding then
        if litres >= tune.tank_l then
            machine.toast("Tank full")
        elseif math.abs(machine.speed()) >= 0.5 then
            machine.toast("Stop the machine to refuel")
        elseif not fuelAtStation(dt) and not fuelStalled then
            machine.toast("Drive to the forward station to refuel")
            fuelLog("refuel asked away from a forward station")
        end
    end
    fuelWasHolding = holding
    local filling = holding and litres < tune.tank_l
        and math.abs(machine.speed()) < 0.5 and fuelAtStation(dt)
    if filling then
        if not fuelRefuelling then
            machine.toast("Refuelling...")
            fuelLog(string.format("refuelling from %.1f L", litres))
        end
        litres = math.min(tune.tank_l, litres + tune.refuel_lps * dt)
        if litres >= tune.tank_l then machine.toast("Tank full") end
    elseif fuelRefuelling then
        machine.toast(string.format("Fuel %d%%", fuelPct(litres)))
        fuelLog(string.format("refuelled to %.1f L", litres))
    end
    fuelRefuelling = filling
    litres = fuelStallStep(litres, engine, holding, fuelAtStation(dt), dt, machine.toast)
    fuelL = litres

    -- Move the hinge to the level.
    local err = fuelDegFor(litres) - (machine.joint("fuel_level") or FUEL_FULL_DEG)
    if engine and math.abs(err) > 0.02 then
        fuelRam:ask(math.clamp(err * 8 / fuelRam:rate(), -1, 1), 1)
    else
        fuelRam:ask(0, 1)
    end

    -- Tell the driver.
    local p = fuelPct(litres)
    if seated and not fuelWasSeated then
        machine.toast(string.format("Fuel %d%%", p))
    end
    fuelWasSeated = seated
    if p > 25 then fuelWarn = 100 end
    if seated then
        if litres <= 0 and fuelWarn > 0 then
            machine.toast(if fuelNative then "Out of fuel: stalled. Hold Refuel for the jerry can"
                else "Out of fuel: hydraulics locked. Refuel at the station")
            fuelWarn = 0
        elseif litres > 0 and p <= 10 and fuelWarn > 10 then
            machine.toast("Fuel 10%: refuel soon")
            fuelWarn = 10
        elseif p <= 25 and p > 10 and fuelWarn > 25 then
            machine.toast("Fuel 25%")
            fuelWarn = 25
        end
    end

    -- The log line.
    fuelLogWait -= dt
    if fuelLogWait <= 0 then
        fuelLogWait = 10
        local key = math.floor(litres * 10 + 0.5)
        if key ~= fuelLogged then
            fuelLogged = key
            fuelLog(string.format("%.1f of %d L (%d%%), burning %.0f L/h, engine %s, seat %s%s",
                litres, tune.tank_l, p, fuelLph, if engine then "on" else "off",
                if seated then "taken" else "empty", if filling then ", refuelling" else ""))
        end
    end
end

local fuelOriginalStep = step
function step(dt)
    fuelOriginalStep(dt)
    fuelStep(dt)
    -- Empty: these asks come after the machine's own, so they stand.
    if fuelL ~= nil and (fuelL :: number) <= 0 then
        for _, r in fuelLock do r:ask(0, 1) end
    end
end


-- ======================================================================
-- Big Dig 988 Planer: milling (written by tools/build_988_planer.py), wrapped round the 988's step above.
-- With milling on (N) and the engine running, the ground under the drum is cut down to the picks' bottom through the
-- mod loader's extended Luau: terrain.dig at each 0.25 m cell's middle with a radius that reaches that cell alone, so
-- the exact amount. The depth is the boom's: lower it to cut deeper (the skids stop it at the deepest cut). The
-- millings drop in a windrow to the right of the head (terrain.fill): concrete, asphalt and rock as gravel.
-- ======================================================================
local PL_CELL = 0.25
local PL_ONE = 0.13
local PL_HALF = 1.600
local PL_DRUM = { 0.000, -0.450, 5.800 }   -- the drum's centre, in the item frame (a body's frame is the item's)
local PL_PICK = 0.600
local PL_CLEAR = 1.800    -- the side plates and skids reach out this far: their strips are cleared too
local PL_SOLE = -0.750      -- the skids' soles, in the item frame: the strips are cut to just under them
local PL_WINDROW = -3.000
local PL_CAP = 4000
local plHead = machine.body("planer_head")
local plFront = machine.body("front")
local plDial = machine.ram("mill_switch_ram")
local plHas = terrain ~= nil and terrain.dig ~= nil and terrain.fill ~= nil and terrain.height ~= nil
local plCut, plOld, plCount = {}, {}, 0          -- each cell's level as cut, so a lagging height is not cut twice
local plHeld = 0
local plOutId: number? = nil
local plIds: { [string]: number } = {}
local plMilled, plPoured, plCells, plConcrete = 0, 0, 0, 0
local plDepth = 0
local plDatum = 0
local plDropWait, plLogWait, plShowWait = 0, 0, 0
local plWasOn = false
local plWarned = false
local plTried: { [string]: boolean } = {}
local plNoFlat: { [string]: boolean } = {}
local PL_CRUSHED = { concrete = "gravel", asphalt = "gravel", rock = "gravel", quartz = "quartz_gravel" }

local function plLog(...)
    if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "bigdig988_planer:", ...)
    end
end

local function plWorld(lx: number, ly: number, lz: number)
    local p = plHead:position()
    local u, f, r = plHead:up(), plHead:forward(), plHead:right()
    return p.x - r.x * lx + u.x * ly + f.x * lz,
           p.y - r.y * lx + u.y * ly + f.y * lz + plDatum,
           p.z - r.z * lx + u.z * ly + f.z * lz
end

local function plCalibrate()
    local p = plFront:position()
    local ok, th = pcall(terrain.height, p.x, p.z)
    local over = plFront:height()
    if ok and th ~= nil and over ~= nil then plDatum = th - (p.y - over) end
end

-- What a material leaves as: its id, found from the ground itself as the drum meets it.
local function plOut(name: string?, id: number?): number?
    if name == nil then return id end
    local want = name
    if tune.crush >= 0.5 and PL_CRUSHED[name] ~= nil then want = PL_CRUSHED[name] end
    if plIds[want] ~= nil then return plIds[want] end
    if want ~= name and crusher_rocks ~= nil and crusher_rocks.material ~= nil then
        local ok, gid = pcall(crusher_rocks.material, want)
        if ok and type(gid) == "number" then
            plIds[want] = gid
            plLog("material", want, "is", gid)
            return gid
        end
    end
    return id
end

-- Every ground cell the drum's circle reaches is cut down to the circle: the bottom of the drum mills a lane, its front
-- eats into whatever it is driven against (a rock face, a bank, a concrete edge), a wall taller than the drum coming
-- down from the bottom, as the ground keeps one height per cell.
local function plMill()
    local budget = tune.max_edits
    local deepest = 0
    local want: { [number]: { number } } = {}
    local nx = math.ceil(2 * PL_CLEAR / 0.2)
    for j = -3, 3 do
        local dz = PL_PICK * j / 3.5
        local drop = math.sqrt(math.max(0, PL_PICK * PL_PICK - dz * dz))
        for i = 0, nx do
            local off = -PL_CLEAR + 0.05 + (2 * PL_CLEAR - 0.1) * i / nx
            local lx = PL_DRUM[1] + off
            local x, y, z, d = 0, 0, 0, drop
            if math.abs(off) <= PL_HALF then
                x, y, z = plWorld(lx, PL_DRUM[2], PL_DRUM[3] + dz)
            else
                -- beside the drum, under a side plate and its skid: cut just below the sole, so the head slides
                -- through a wall or a bank instead of hanging on it
                x, y, z = plWorld(lx, PL_SOLE - 0.03, PL_DRUM[3] + dz)
                d = 0
            end
            local ix, iz = math.floor(x / PL_CELL), math.floor(z / PL_CELL)
            local key = ix * 1000003 + iz
            local w = want[key]
            if w == nil or y - d < w[3] then
                want[key] = { (ix + 0.5) * PL_CELL, (iz + 0.5) * PL_CELL, y - d }
            end
        end
    end
    for key, w in want do
        local cx, cz, bottom = w[1], w[2], w[3]
        local ok, h = pcall(terrain.height, cx, cz)
        if ok and h ~= nil then
            local was = plCut[key] or plOld[key]
            local top = if was ~= nil then math.min(h, was) else h
            local cut = top - bottom
            if cut > deepest then deepest = cut end
            if cut > 0.01 and cut < 12 and budget >= 1 then
                budget -= 1
                local okm, name, id = false, nil, nil
                if terrain.material ~= nil then okm, name, id = pcall(terrain.material, cx, top - 0.02, cz) end
                if okm and name ~= nil and id ~= nil then plIds[name] = id end
                local step = math.min(0.6, cut)
                local okd, v = pcall(terrain.dig, cx, cz, PL_ONE, step)
                local m3 = if okd and type(v) == "number" then math.abs(v) else 0
                -- flatten only real ground: no material here is open air (a rock prop stands on the ground),
                -- and flattening that, or a cell flatten once raised, builds a column of sand
                if m3 <= 0 and terrain.flatten ~= nil and okm and name ~= nil and not plNoFlat[key] then
                    -- the dig took nothing (rock will not dig): bring the cell down to the level instead
                    local okf, fv = pcall(terrain.flatten, cx, cz, PL_ONE, top - step)
                    local taken = if okf and type(fv) == "number" and fv < 0 then -fv else 0
                    if okf and type(fv) == "number" and fv > 0.01 then plNoFlat[key] = true end
                    local what = tostring(if okm then name else "?")
                    if not plTried[what] then
                        plTried[what] = true
                        plLog(string.format("%s: dig took %s, flatten took %s (%s)", what, tostring(v),
                            tostring(fv), if okf then "ok" else "error"))
                    end
                    m3 = taken
                end
                if plCut[key] == nil then
                    plCount += 1
                    if plCount >= PL_CAP then plOld, plCut, plCount = plCut, {}, 0 end
                end
                plCut[key] = top - step
                if m3 > 0 then
                    plMilled += m3
                    plHeld += m3 * tune.swell
                    plCells += 1
                    if name == "concrete" then plConcrete += 1 end
                    local out = plOut(if okm then name else nil, if okm then id else nil)
                    if out ~= nil then plOutId = out end
                end
            end
        end
    end
    plDepth = deepest
end

local function plWindrow(dt: number)
    plDropWait -= dt
    if plDropWait > 0 or plHeld < 0.03 or plOutId == nil then return end
    plDropWait = 0.15
    local x, _, z = plWorld(PL_DRUM[1] - PL_HALF - tune.throw_m, PL_DRUM[2], PL_DRUM[3] - 0.4)
    local r = 0.9
    local ask = math.min(0.4, plHeld / (math.pi * r * r) * 2)
    local ok, v = pcall(terrain.fill, x, z, r, ask, plOutId)
    local m3 = if ok and v ~= nil and v > 0 then v else ask * math.pi * r * r * 0.5
    m3 = math.min(m3, plHeld)
    plHeld -= m3
    plPoured += m3
end

local function plStep(dt: number)
    local running = machine.running()
    local on = machine.lever("mill") >= 0.5 and running
    plDial:ask(math.clamp(((if on then 10 else -10) - machine.joint("mill_switch")) * 0.25, -1, 1), 1)
    if not plHas then
        if on and not plWarned then
            plWarned = true
            machine.toast("Milling needs the mod loader's extended Luau (MODS page)")
        end
        return
    end
    local host = loader == nil or loader.is_host == nil or loader.is_host()
    if on ~= plWasOn then
        plWasOn = on
        plLog(string.format("milling %s: %d cells, %.1f m3 milled, %.1f m3 out", if on then "on" else "off",
            plCells, plMilled, plPoured))
    end
    if on and host then
        plCalibrate()
        plMill()
    elseif not on then
        plDepth = 0
    end
    if host then plWindrow(dt) end
    plShowWait -= dt
    if plShowWait <= 0 and loader ~= nil and loader.show ~= nil and machine.occupied() then
        plShowWait = 0.5
        local text = if on then string.format("MILLING  cut %.0f cm  |  %.1f m3 milled  |  N: drum off", plDepth * 100, plMilled)
            else "Drum off  |  N: milling on, lower the boom to cut"
        pcall(loader.show, "bigdig988_planer", text, 1.0)
    end
    plLogWait -= dt
    if plLogWait <= 0 and on then
        plLogWait = 10
        plLog(string.format("milling: speed %.2f m/s, cut %.2f m, %d cells (%d concrete), %.2f m3 milled, held %.2f, out %.2f",
            math.abs(machine.forward_speed()), plDepth, plCells, plConcrete, plMilled, plHeld, plPoured))
    end
end

local plOriginalStep = step
function step(dt)
    plOriginalStep(dt)
    plStep(dt)
end
