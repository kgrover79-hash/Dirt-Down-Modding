-- Experimental visual Z-bar linkage. No physics bodies or joint limits changed.
local SZ,SY=3.47000000,0.76000000
local KZ,KY=4.45000000,-0.17000000
local BZ,BY=4.57000000,-0.56000000
local L,M=1.12294256,1.26019840
local REST=-1.81361517
local BRANCH=-1
local rocker=nil
function render(dt)
 if rocker==nil then rocker=machine.part("tilt_rocker") end
 if rocker==nil then return end
 local a=math.rad(machine.joint("coupler_mount.curl")-machine.joint("boom_joint"))
 local c,s=math.cos(a),math.sin(a)
 local dz,dy=KZ-BZ,KY-BY
 local z,y=BZ+dz*c-dy*s-SZ,BY+dz*s+dy*c-SY
 local d=math.sqrt(z*z+y*y)
 if d<0.0001 then return end
 local m=(L*L-M*M+d*d)/(2*d)
 local h=BRANCH*math.sqrt(math.max(0,L*L-m*m))
 local jz,jy=(m*z-h*y)/d,(m*y+h*z)/d
 local delta=(math.deg(math.atan2(jy,jz)-REST)+180)%360-180
 rocker:turn(-delta)
end


-- ---------------------------------------------------------------------------------------------------------------
-- Big Dig: rotating beacons. The reflector strips inside each amber beacon spin while the engine runs
-- (always, if this game does not report revs to the render script).
local bd_beacons = {}
for i = 1, 4 do local ok, p = pcall(machine.part, "beacon_rot_" .. i) if ok and p then table.insert(bd_beacons, p) end end
local bd_angle = 0
local function bd_spin(dt)
	local ok, rpm = pcall(machine.rpm)
	local on = (not ok) or type(rpm) ~= "number" or rpm > 100
	if on then bd_angle = (bd_angle + dt * 540) % 360 end
	for _, p in bd_beacons do pcall(function() p:turn(bd_angle) end) end
end


-- ---------------------------------------------------------------------------------------------------------------
-- Big Dig: brake / reverse / indicator lamps, exhaust rain-cap, radiator fan and powered ladder.
-- Render scripts see only what every game has, so the lamps follow the machine's own motion: brake lamps when it
-- slows hard, reverse lamps when it backs up, indicators from the articulation (988) or as amber warning flashers.
local function bdp(n) local ok, p = pcall(machine.part, n) if ok then return p end return nil end
local function bdn(f, ...) local ok, v = pcall(f, ...) if ok and type(v) == "number" then return v end return 0 end
local function bdturn(p, a) if p then pcall(function() p:turn(a) end) end end
local BD = { kind = "988", t = 0, v = 0, hold = 0, flap = 0, fan = 0, lad = 0, ladhold = 0, slew = nil }
local L = { brake = { bdp("lamp_brake_l"), bdp("lamp_brake_r") }, rev = { bdp("lamp_rev_l"), bdp("lamp_rev_r") },
            ind_l = { bdp("lamp_ind_l"), bdp("lamp_ind_fl") }, ind_r = { bdp("lamp_ind_r"), bdp("lamp_ind_fr") } }
local flaps = { bdp("bd_flap_1"), bdp("bd_flap_2") }
local fanp, ladp = bdp("bd_fan"), bdp("bd_ladder")
local function setl(list, on) for _, p in list do bdturn(p, if on then 180 else 0) end end
local function bd_extra(dt)
	if dt <= 0 then return end
	BD.t += dt
	local v = bdn(machine.forward_speed)
	local a = (v - BD.v) / dt
	BD.v = v
	if math.abs(v) > 0.2 and v * a < -0.6 then BD.hold = 0.7 end
	BD.hold = math.max(0, BD.hold - dt)
	local blink = (BD.t * 1.4) % 1 < 0.5
	local left, right = false, false
	if BD.kind == "988" then
		local art = bdn(machine.joint, "articulate")
		left, right = art > 6, art < -6
	elseif BD.kind == "d11" then
		left = v < -0.1
		right = left
	else
		left = math.abs(v) > 0.1
		right = left
	end
	setl(L.brake, BD.hold > 0)
	setl(L.rev, v < -0.1)
	setl(L.ind_l, left and blink)
	setl(L.ind_r, right and blink)
	local effort = math.clamp(bdn(machine.drive_load) + 0.5 * math.clamp(math.abs(bdn(machine.cut_force)) / 200000, 0, 1), 0, 1)
	local ok_run, run_now = pcall(machine.running)
	local want = if ok_run and run_now then 10 + 45 * effort + 6 * math.sin(BD.t * (17 + 20 * effort)) else 0
	BD.flap += (want - BD.flap) * (1 - math.exp(-dt / 0.06))
	for _, f in flaps do bdturn(f, BD.flap) end
	BD.fan = (BD.fan + dt * (900 + 1300 * effort)) % 360
	bdturn(fanp, BD.fan)
	if ladp then
		local s = bdn(machine.joint, "slew_joint")
		local slewing = BD.slew ~= nil and math.abs(s - BD.slew) > 0.02
		BD.slew = s
		if math.abs(v) > 0.05 or slewing then BD.ladhold = 3 end
		BD.ladhold = math.max(0, BD.ladhold - dt)
		BD.lad += ((if BD.ladhold > 0 then 55 else 0) - BD.lad) * (1 - math.exp(-dt / 0.5))
		bdturn(ladp, BD.lad)
	end
end

local bd_render_orig = render
function render(dt)
	bd_render_orig(dt)
	bd_spin(dt)
	bd_extra(dt)
end

-- ======================================================================
-- Fuel billing (multiplayer-safe), added after the machine's own render script above,
-- which is unchanged: the render it defines last is wrapped here. With the mod loader's
-- extended Luau on, the host's game watches the synced fuel hinge rise and takes the
-- price of what was added; every game logs what it saw bought when tune.fuel_log is on.
-- It also shows the level near the machine (below).
-- ======================================================================
local FUEL_RLABEL = "Big Dig 988"
local FUEL_R_EMPTY_DEG, FUEL_R_FULL_DEG = -88, 88
local fuelLast: number? = nil -- litres at the last tick
local fuelLow = 0              -- lowest level since the last bill
local fuelQuiet = 0            -- seconds since the level last rose

local function fuelRLitres(): number
    local s = (machine.joint("fuel_level") - FUEL_R_EMPTY_DEG) / (FUEL_R_FULL_DEG - FUEL_R_EMPTY_DEG)
    return math.clamp(s, 0, 1) * tune.tank_l
end

local function fuelIsHost(): boolean
    return loader ~= nil and loader.is_host ~= nil and world ~= nil and world.add_money ~= nil
        and loader.is_host()
end

local function fuelRLog(text: string)
    if tune.fuel_log >= 0.5 and loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "fuel " .. FUEL_RLABEL .. ": " .. text)
    end
end

local function fuelBill(dt: number)
    local now = fuelRLitres()
    if fuelLast == nil or machine.stream_held() then
        fuelLast, fuelLow, fuelQuiet = now, now, 0
        return
    end
    local rise = now - (fuelLast :: number)
    fuelLast = now
    -- A jump far faster than the pump fills is a reset (a new or respawned machine
    -- standing full, a reload), not fuel bought: start again from here.
    if rise > tune.refuel_lps * 0.5 + 5 then
        fuelLow, fuelQuiet = now, 0
        return
    end
    if rise > 0.01 then fuelQuiet = 0 else fuelQuiet += dt end
    if now < fuelLow then fuelLow = now end
    -- Bill the net rise once filling has paused for a second, ignoring wobble under 2 L.
    local bought = now - fuelLow
    if bought >= 2 and fuelQuiet >= 1 then
        if fuelIsHost() and tune.price_per_l > 0 then
            local cost = math.floor(bought * tune.price_per_l * 100 + 0.5) / 100
            local ok = pcall(world.add_money, -cost)
            fuelRLog(string.format("host billed $%.2f for %.1f L%s", cost, bought, if ok then "" else " (failed)"))
        else
            fuelRLog(string.format("saw %.1f L put in; not the host's game, no charge here", bought))
        end
        fuelLow = now
    end
end

-- The level on screen, first and third person alike, only to the player driving this
-- machine: on the Tracked Jaw HUD's FUEL panel when that is installed, else on the
-- loader's Fuel (L) bar. A render script cannot read the seat, so it asks the loader which
-- machine this player drives (loader.controlled) and which machine this is (the one
-- nearest its own body, looked up every 2 s).
local fuelGaugeBody = machine.body("rear")
local fuelMyName: string? = nil
local fuelNameWait = 0

local function fuelDrivingThis(dt: number): boolean
    if loader == nil or loader.controlled == nil or world == nil or world.nearest == nil then
        return false
    end
    local okc, driving = pcall(loader.controlled)
    if not okc or type(driving) ~= "string" then return false end
    if string.find(driving, "walker", 1, true) then return false end -- on foot
    fuelNameWait -= dt
    -- look again soon while the name does not match, so boarding shows it at once
    if fuelMyName == nil or fuelNameWait <= 0 then
        fuelNameWait = if driving == fuelMyName then 2 else 0.25
        -- world.nearest gives the machine as a table { name, position } and its distance
        local ok, near, dist = pcall(world.nearest, fuelGaugeBody:position())
        local name = if ok and type(near) == "table" then near.name else nil
        if type(name) == "string" and type(dist) == "number" and dist <= tune.fuel_gauge_m
            and not string.find(name, "walker", 1, true) then
            fuelMyName = name
        end
    end
    return driving == fuelMyName
end

local function fuelShowLevel(dt: number)
    if tune.fuel_gauge < 0.5 or not fuelDrivingThis(dt) then return end
    local l = fuelRLitres()
    if loader.tracked_jaw_fuel ~= nil then
        pcall(loader.tracked_jaw_fuel, l / tune.tank_l, l)
    elseif loader.gauge ~= nil then
        pcall(loader.gauge, "bigdig988_fuel", "Fuel (L)", math.floor(l + 0.5), 0, tune.tank_l, 0.5)
    end
end

local fuelOriginalRender = render
function render(dt)
    fuelOriginalRender(dt)
    fuelBill(dt)
    fuelShowLevel(dt)
end
