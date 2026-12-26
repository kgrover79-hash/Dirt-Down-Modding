-- ======================================================================
-- RGC ModLoader (rgc_ml_patch v1). RGC ModLoader gives machine scripts loader.get / loader.set, values shared by
-- every script on this game, in place of the Dirt Town Mod Loader's store and world: the local `store` below stands in
-- for the store, and rgcTrucks finds the RGC fuel trucks by what each truck's render script writes there ("rgc_fuel"
-- "trucks", and "trk/<id>": its position, its diesel and a count it moves on every half second), so only a truck
-- that is running on this game is found.
-- ======================================================================
local store = store
if store == nil and loader ~= nil and loader.get ~= nil and loader.set ~= nil then
    local function rgcKey(m: string, k: string): string
        local s = m .. "/" .. k
        if #s <= 63 then return s end
        local h = 5381
        for i = 1, #s do h = (h * 33 + string.byte(s, i)) % 4294967296 end
        return string.sub(s, 1, 50) .. "#" .. string.format("%08x", h)
    end
    store = {
        get = function(m: string, k: string): any return loader.get(rgcKey(m, k)) end,
        set = function(m: string, k: string, v: any) loader.set(rgcKey(m, k), v) end,
    }
end
local rgcClock = 0
local rgcScan = -1
local rgcSeen: { [string]: { seq: string, at: number } } = {}
local rgcTruckId: string? = nil
local rgcTruckAny = false
local function rgcTrucks(pos): (string?, boolean)
    if store == nil or store.get == nil then return nil, false end
    if rgcClock - rgcScan < 0.5 and rgcScan >= 0 then return rgcTruckId, rgcTruckAny end
    rgcScan = rgcClock
    rgcTruckId, rgcTruckAny = nil, false
    local okL, list = pcall(store.get, "rgc_fuel", "trucks")
    if not okL or type(list) ~= "string" then return nil, false end
    local best = (tune.truck_m or 10) + 0.001
    for id in string.gmatch(list, "%d+") do
        local okE, e = pcall(store.get, "rgc_fuel", "trk/" .. id)
        if okE and type(e) == "string" then
            local x, y, z, l, seq = string.match(e, "^([%-%d%.]+),([%-%d%.]+),([%-%d%.]+),([%-%d%.]+),(%d+)$")
            if x ~= nil then
                local s = rgcSeen[id]
                if s == nil or s.seq ~= seq then rgcSeen[id] = { seq = seq :: string, at = rgcClock } end
                if rgcClock - rgcSeen[id].at < 3 then
                    rgcTruckAny = true
                    local d = math.sqrt((tonumber(x) - pos.x) ^ 2 + (tonumber(y) - pos.y) ^ 2 + (tonumber(z) - pos.z) ^ 2)
                    if (tonumber(l) or 0) > 5 and d < best then best, rgcTruckId = d, "rgc" .. id end
                end
            end
        end
    end
    return rgcTruckId, rgcTruckAny
end
-- ======================================================================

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
local FUEL_LABEL = "Big Dig 988 Planer"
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
local svcExtra = 0 -- extra L/h from an overdue service or worn parts (rgc_service_patch)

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

-- Where to refuel (RGC site set, asphalt_site_pack 1.6): beside an RGC fuel truck that has diesel in its tank (within
-- tune.truck_m), or at the pumps of an RGC fuel station placed with CZ Site Build (within tune.pump_m of its middle).
-- While a fuel station stands on the site and tune.pumps_only is 1, not at a forward station; with none placed, at a
-- forward station as before.
local FUEL_PUMPS, FUEL_TRUCK = "asp_rgc_fuel", "rgc_fuel_truck"
local fuelHasPumps = false
local fuelFromTruck = false
local fuelPumpsSaid: boolean? = nil
local function fuelTruckNear(pos): boolean
    local ok, t, td = pcall(world.nearest, pos, FUEL_TRUCK)
    if not ok or t == nil or type(td) ~= "number" or td > (tune.truck_m or 10) then return false end
    local name = if type(t) == "table" then t.name else t
    if type(name) ~= "string" then return true end
    local okL, l = pcall(function() return store.get("rgc_fuel", "truck/" .. name .. "/l") end)
    local litres = if okL then tonumber(l) else nil
    return litres == nil or litres > 5
end
local function fuelNearPumps(pos): boolean
    fuelFromTruck = fuelTruckNear(pos)
    if fuelFromTruck then return true end
    local okp, p, pd = pcall(world.nearest, pos, FUEL_PUMPS)
    local has = okp and p ~= nil and type(pd) == "number"
    if has ~= fuelPumpsSaid and loader ~= nil and loader.log ~= nil and (tune.fuel_log or 1) >= 0.5 then
        fuelPumpsSaid = has
        pcall(loader.log, if has then string.format("fuel: RGC fuel pumps on the site, %.0f m away", pd) else "fuel: no RGC fuel pumps on the site")
    end
    fuelHasPumps = has
    local atPumps = has and pd <= (tune.pump_m or 12)
    if atPumps or (has and (tune.pumps_only or 1) >= 0.5) then return atPumps end
    return false      -- never at the shop trailer
end

local function fuelAtStation(dt: number): boolean
    if world == nil or world.nearest == nil then
        -- RGC ModLoader: beside a running RGC fuel truck while one is on the site (tune pumps_only), else anywhere
        local t, any = rgcTrucks(fuelBody:position())
        fuelFromTruck = t ~= nil
        if t ~= nil then return true end
        if any and (tune.pumps_only or 1) >= 0.5 then return false end
        return tune.refuel_anywhere_without_loader >= 0.5
    end
    fuelStationCheck -= dt
    if fuelStationCheck <= 0 then
        fuelStationCheck = 0.5
        fuelNearStation = fuelNearPumps(fuelBody:position())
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
    if litres <= 0 and (true) then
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


-- Fuel kept across a respawn. A machine ordered again at the station (or sent back and
-- brought again) comes with a full tank; its level is kept instead, per site and per
-- machine name ("delivered_<item>", "delivered_<item>_2"), in the loader's store, which
-- each player's game keeps (mods\.data\fuel_system.txt). Every game records the synced
-- tank level, but never a fresh full tank; a fill at the station is recorded, full too.
-- Without the loader's extended Luau nothing is kept.
local FUEL_STORE = "fuel_system"
local fuelSiteKey: string? = nil
local fuelOwnName: string? = nil
local fuelOwnWait = 0
local fuelPBody = machine.body("rear")

-- The site, told apart by where its fixed forward stations stand (the loader gives scripts
-- no site name; a station truck drives about, so it is left out).
local function fuelSite(): string?
    if fuelSiteKey ~= nil then return fuelSiteKey end
    if world == nil or world.machines == nil then return nil end
    local ok, list = pcall(world.machines)
    if not ok or type(list) ~= "table" or #list == 0 then return nil end
    local parts = {}
    for _, mm in list do
        local n = if type(mm) == "table" then mm.name else nil
        local p = if type(mm) == "table" then mm.position else nil
        if type(n) == "string" and p ~= nil and string.find(n, "forward_station", 1, true)
            and not string.find(n, "truck", 1, true) then
            table.insert(parts, string.format("%d,%d", math.floor(p.x + 0.5), math.floor(p.z + 0.5)))
        end
    end
    table.sort(parts)
    fuelSiteKey = if #parts > 0 then table.concat(parts, ";", 1, math.min(#parts, 3)) else "site"
    return fuelSiteKey
end

-- This machine's name on the site: the machine nearest its own body.
local function fuelOwn(dt: number): string?
    if fuelOwnName ~= nil then return fuelOwnName end
    fuelOwnWait -= dt
    if fuelOwnWait > 0 or world == nil or world.nearest == nil then return nil end
    fuelOwnWait = 0.5
    local ok, near, dist = pcall(world.nearest, fuelPBody:position())
    local n = if ok and type(near) == "table" then near.name else nil
    if type(n) == "string" and type(dist) == "number" and dist <= 6
        and not string.find(n, "walker", 1, true) then
        fuelOwnName = n
    end
    return fuelOwnName
end

local function fuelKey(dt: number): string?
    if store == nil or store.get == nil then return nil end
    local name = fuelOwn(dt)
    local site = fuelSite()
    if name == nil or site == nil then return nil end
    return string.sub("lvl|" .. site .. "|" .. name, 1, 128)
end

local function fuelKept(dt: number): number?
    local k = fuelKey(dt)
    if k == nil then return nil end
    local ok, v = pcall(store.get, FUEL_STORE, k)
    return if ok and type(v) == "number" then math.clamp(v, 0, tune.tank_l) else nil
end

local function fuelKeep(dt: number, litres: number)
    local k = fuelKey(dt)
    if k == nil or store.set == nil then return end
    pcall(store.set, FUEL_STORE, k, math.floor(litres * 10 + 0.5) / 10)
end

local fuelRestoreWait = 0  -- seconds left to look for a kept level after reading a full tank

local function fuelStep(dt: number)
    if fuelL == nil then
        local l = fuelLitresAt(machine.joint("fuel_level") or FUEL_FULL_DEG)
        fuelL = l
        local p = fuelPct(l)
        fuelWarn = if l <= 0 then 0 elseif p <= 10 then 10 elseif p <= 25 then 25 else 100
        fuelLog(string.format("read %.1f of %d L (%d%%) from the tank hinge", l, tune.tank_l, p))
        if l >= tune.tank_l - 0.5 then fuelRestoreWait = 5 end
    end
    local litres = fuelL :: number
    -- A full tank just read may be a respawn: take the level this machine had, if kept.
    if fuelRestoreWait > 0 then
        fuelRestoreWait -= dt
        local kept = fuelKept(dt)
        if kept ~= nil then
            fuelRestoreWait = 0
            if kept < litres - 0.5 then
                litres = kept
                local p = fuelPct(litres)
                fuelWarn = if litres <= 0 then 0 elseif p <= 10 then 10 elseif p <= 25 then 25 else 100
                fuelLog(string.format("respawned: kept level %.1f L (%d%%) restored", litres, p))
            end
        end
    end
    local engine = machine.running()
    local seated = machine.occupied()

    -- Burn: idle to full by how hard the engine works.
    fuelLph = 0
    local fuelExtra: number = svcExtra
    if (engine or fuelExtra > 0) and litres > 0 then
        local eng = if engine then tune.idle_lph + (tune.full_lph - tune.idle_lph) * machine.load() else 0
        fuelLph = (eng + fuelExtra) * tune.burn_x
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
            machine.toast((if (world == nil or world.nearest == nil) and rgcTruckAny then "Park beside the RGC fuel truck to refuel" elseif fuelHasPumps then "Drive to the RGC fuel pumps or a fuel truck to refuel" else "Buy an RGC fuel tank at the shop to refuel"))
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
    rgcClock += dt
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
        pcall(rgc_diagnostics and rgc_diagnostics.note or loader.show, "bigdig988_planer", text, 1.0)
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

-- ======================================================================
-- RGC service and wear
-- ======================================================================
do
    local body, native = fuelBody, loader ~= nil and loader.fuel_key ~= nil
    local log = fuelLog
    -- RGC service and wear (rgc_tanks_patch v3), as on the RGC machines: engine hours since the last service and wear on the
    -- planer teeth, together in one [[value]]: hours in ninety-ninths of twice service_h, times ten, and the wear below ten
    local PART = "Planer teeth"
    local up = machine.value("upkeep")
    local hours: number? = nil
    local wear, extra, shold, swait, splace, hsaid, wsaid, sat, offered = 0, 0, 0, 0, "", 0, 0, false, ""
    local function note(text: string, grade: number)
        if not machine.occupied() then return end
        if loader ~= nil and loader.rgc_note ~= nil then pcall(loader.rgc_note, text, grade, 7, "RGC SERVICE") else machine.toast(string.sub(text, 1, 60)) end
    end
    local pm, heat, hot, speed_was = 0, 60, false, 0
    local POWER = false
    local broken, drag, roll = false, 0, 0
    -- which maintenance comes next, from how many were done: PM1, PM2, PM1, PM4, round and round
    local PM = { [0] = "PM1", "PM2", "PM1", "PM4" }
    local PM_X = { [0] = 1, 1.6, 1, 2.5 }
    -- the coolant: hot under load, and much hotter with old oil and clogged filters. At 112 C the engine protects itself
    local function health(dt: number, engine: boolean, h: number, w: number, due: number): number
        local old = math.clamp((h - due) / due, 0, 1)
        local want = if engine then 82 + (14 + 24 * old) * machine.load() else 20
        heat += (want - heat) * math.min(1, dt / (if engine then 60 else 100))
        if engine and not hot and heat >= 112 then
            hot = true
            note("COOLANT 112 C: engine protection. Service it, fluids are worn out", 2)
        end
        if hot then
            local can = loader ~= nil and loader.fuel_stall ~= nil and tune.heat_stop >= 0.5
            if can and heat >= 95 then pcall(loader.fuel_stall, true) end
            if heat < 95 then
                hot = false
                if can then pcall(loader.fuel_stall, false) end
                note("Engine cooled down. Start it and take it for service", 1)
            end
        end
        -- a crash knocks the machine about
        local v = math.abs(machine.speed())
        local lost = speed_was - v
        speed_was = if lost > 3 then v else math.max(v, speed_was - 15 * dt)
        if lost > 3 and lost < 40 then
            w = math.min(100, w + lost * tune.crash_wear)
            note(string.format("Hard hit: %.0f%% more wear", lost * tune.crash_wear), 1)
        end
        -- breakdowns: only a machine run past its service, or on worn out parts, and never by surprise in good order.
        -- A hose: the hydraulics are dead. The turbo: it only crawls. New parts from a truck put it right
        if broken then
            w = 100
        elseif engine and tune.breakdowns >= 0.5 then
            roll += dt / tune.hour_s
            if roll >= 0.25 then
                roll = 0
                local risk = tune.break_per_h * 0.25 * (old + math.clamp((w - 80) / 20, 0, 1))
                local s = math.sin(h * 12.9898 + heat * 78.233 + body:position().x * 3.7 + w * 0.731) * 43758.5453
                if s - math.floor(s) < risk then
                    broken, w = true, 100
                    note(if POWER and pm % 2 == 1 then "TURBO FAILED: it can only crawl. Bring a fuel or service truck" else "HYDRAULIC HOSE BLOWN: bring a fuel or service truck beside it", 2)
                end
            end
        end
        drag = if broken and POWER and pm % 2 == 1 then math.clamp((v - 1.2) / 1.5, 0, 0.6) else 0
        return w
    end
    local function service_place(): string
        if world == nil or world.nearest == nil then return "workshop" end
        local pos = body:position()
        local function by(part: string, m: number): (boolean, boolean)
            local ok, t, d = pcall(world.nearest, pos, part)
            local any = ok and t ~= nil and type(d) == "number"
            return any, any and d <= m
        end
        local shop, at_shop = by("asp_rgc_workshop", tune.workshop_m)
        if at_shop then return "workshop" end
        if not shop then
            local _, station = by("forward_station", 20)
            if station then return "workshop" end
        end
        for _, t in { "rgc_fuel_truck", "service_truck" } do
            local _, beside = by(t, 10)
            if beside then return "truck" end
        end
        return ""
    end
    local function upkeep(dt: number, engine: boolean, held: boolean, still: boolean, filling: boolean)
        local due = tune.service_h
        local fresh = hours == nil
        if fresh then
            local v = up:get()
            local size = math.abs(v)
            local a = math.floor(size / 10 + 0.0005)
            local index = if v < 0 then a + 100 else a
            pm = math.floor(index / 50)
            hours, wear = (index % 50) / 49 * due * 2, math.clamp((size - a * 10 - 0.25) / 0.09, 0, 100)
            broken = size - a * 10 > 9.4
        end
        local h, w = hours :: number, wear
        extra = 0
        if engine then
            local hrs = dt / tune.hour_s
            h = math.min(h + hrs, due * 2)
            w = math.min(w + 100 * hrs * (0.25 + 0.75 * math.clamp(machine.load(), 0, 1)) / tune.wear_h, 100)
            if h > due then extra += tune.idle_lph * tune.overdue_x * math.min(1, (h - due) / (due * 0.5) + 0.5) end
            if w > 75 then extra += tune.idle_lph * tune.worn_x * (w - 75) / 25 end
        end
        w = health(dt, engine, h, w, due)
        local hs = if h >= due then 2 elseif h >= due * 0.9 then 1 else 0
        local ws = if w >= 99.9 then 2 elseif w >= 80 then 1 else 0
        if fresh then hsaid, wsaid = hs, ws end
        if hs > hsaid then
            note(if hs == 2 then "Service OVERDUE: burning extra fuel. Go to a fuel or service truck" else string.format("Service due in %.0f h", due - h), hs)
        end
        if ws > wsaid then
            note(if ws == 2 then PART .. " worn out: burning extra fuel. Go to a fuel or service truck" else string.format("%s %.0f%% worn", PART, w), ws)
        end
        hsaid, wsaid = hs, ws

        swait -= dt
        if swait <= 0 then
            swait = 0.5
            splace = service_place()
        end
        local want_h = splace ~= "" and h >= due * tune.service_min
        local want_w = splace ~= "" and w >= tune.parts_min
        local seated = machine.occupied()
        if seated and not sat then
            note(string.format("%s  |  %s %.0f%% worn", if h >= due then "Service OVERDUE" else string.format("Service in %.0f h", due - h), PART, w), math.max(hs, ws))
        end
        sat = seated
        local offer = if want_h and want_w then "both" elseif want_h then "service" elseif want_w then "parts" else ""
        if offer ~= offered and offer ~= "" and still and seated then
            local cost = (if want_h then math.floor(tune.service_price * PM_X[pm] + 0.5) else 0) + (if want_w then math.floor(tune.parts_price * w / 100 + 0.5) else 0)
            note(string.format("%shold Refuel: %s, $%d", if native then "Engine off, " else "Stop and ", if broken then "repair it" elseif offer == "both" then PM[pm] .. " service and new " .. string.lower(PART) elseif offer == "parts" then "new " .. string.lower(PART) else PM[pm] .. " service", cost), 1)
            offered = offer
        elseif offer == "" then
            offered = ""
        end
        if offer ~= "" and still and held and not filling and (not engine or not native) then
            if shold == 0 then note(string.format("Servicing... keep holding Refuel (%.0f s)", tune.service_s), 0) end
            shold += dt
            if shold >= tune.service_s then
                shold = 0
                log(string.format("serviced at %.1f h, %s %.0f%% worn (%s)", h, PART, w, offer))
                if want_h then h, hsaid, pm = 0, 0, (pm + 1) % 4 end
                if want_w then w, wsaid, broken = 0, 0, false end
                note(if want_w then "Done: new " .. string.lower(PART) .. " fitted" else "Service done", 0)
            end
        else
            shold = 0
        end
        hours, wear = h, w
        local index = math.floor(h / (due * 2) * 49 + 0.5) + pm * 50
        local rest = if broken then 9.65 else 0.25 + w * 0.09
        up:set(if index < 100 then index * 10 + rest else -((index - 100) * 10 + rest))
    end

    local before = step
    function step(dt)
        before(dt)
        local engine = machine.running()
        local held = fuelRefuelHeld(engine, machine.occupied(), body:position())
        upkeep(dt, engine, held, math.abs(machine.speed()) < 0.3, fuelRefuelling)
        svcExtra = extra
        if broken then for _, r in fuelLock do r:ask(0, 1) end end
    end
end
