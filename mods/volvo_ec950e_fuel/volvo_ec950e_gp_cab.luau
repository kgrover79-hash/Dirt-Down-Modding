-- Volvo EC950E cab script, the item's [scripts] cab: what is seen from the seat and nowhere else.
-- cab(dt, fresh) runs each tick only on the game whose eye is in this cab. It moves:
--   * the two joysticks and the two travel levers with the hands (or, on a watching game, with the rams and belts),
--   * the hydraulic safety lever: up (locked) while the engine is off, down while it runs,
--   * the main monitor: live engine revs on four seven-segment digits, engine and hydraulic load bars, ECO / POWER,
--   * the Co-Pilot tablet: the boom, arm and bucket drawn at their real angles, and the bucket teeth's depth.
-- A digit's segments, a bar's cells and the mode letters are parts of their own (cab_scr_*), each turned 180 degrees
-- about its own long axis to lie face down behind the screen when it is off. Its figures are the item's [tune].

local part = machine.part
local stickL, stickR = part("cab_stick_l"), part("cab_stick_r")
local travL, travR = part("cab_travel_l"), part("cab_travel_r")
local lock = part("cab_lock")
local cpBoom, cpStick, cpBkt = part("cab_scr_cp_boom"), part("cab_scr_cp_stick"), part("cab_scr_cp_bkt")
local modeE, modeP = part("cab_scr_mode_e"), part("cab_scr_mode_p")
local depMinus = part("cab_scr_dep_m")

local LETTERS = { "a", "b", "c", "d", "e", "f", "g" }
local DIGITS = { [0] = "abcdef", [1] = "bc", [2] = "abdeg", [3] = "abcdg", [4] = "bcfg",
	[5] = "acdfg", [6] = "acdefg", [7] = "abc", [8] = "abcdefg", [9] = "abcdfg" }
local PATTERN = {}
for d = 0, 9 do
	local t = {}
	for k = 1, 7 do
		t[k] = string.find(DIGITS[d], LETTERS[k], 1, true) ~= nil
	end
	PATTERN[d] = t
end

local function digitParts(prefix, n)
	local out = {}
	for i = 1, n do
		local segs = {}
		for k = 1, 7 do
			segs[k] = part(prefix .. tostring(i - 1) .. LETTERS[k])
		end
		out[i] = segs
	end
	return out
end
local function barParts(prefix)
	local out = {}
	for j = 1, 10 do
		out[j] = part(prefix .. tostring(j - 1))
	end
	return out
end
local rpmDigits = digitParts("cab_scr_rpm", 4)
local depDigits = digitParts("cab_scr_dep", 3)
local loadBar, hydBar = barParts("cab_scr_bl"), barParts("cab_scr_bh")

-- what each flip part last showed, so a part is turned only when it changes
local shown = {}
local function show(p, on)
	if shown[p] ~= on then
		p:turn(if on then 0 else 180)
		shown[p] = on
	end
end
local function setDigit(segs, d)
	local pat = if d ~= nil then PATTERN[d] else nil
	for k = 1, 7 do
		show(segs[k], pat ~= nil and pat[k])
	end
end
local function setBar(cells, share)
	local n = math.floor(math.clamp(share, 0, 1) * 10 + 0.5)
	for j = 1, 10 do
		show(cells[j], j <= n)
	end
end

-- the arm's geometry at rest, in the machine's forward (z) and up (y), metres
local P0Z, P0Y = 0.240377, 2.731
local BOOM_LEN, STICK_LEN = 8.384285, 3.81459
local TIP_Z, TIP_Y = 2.615, -1.056 -- bucket teeth from the bucket pin at rest
local function teethHeight(boom, stick, bucket)
	local a1 = math.rad(boom)
	local a2 = a1 - math.rad(stick)
	local a3 = a2 - math.rad(bucket)
	return P0Y + BOOM_LEN * math.sin(a1) + STICK_LEN * math.sin(a2) + TIP_Z * math.sin(a3) + TIP_Y * math.cos(a3) - tune.ground_y
end

local CONTROLS = { "reach", "slew", "lift", "tilt" }
local SLEW = { "slew_joint", "slew3_joint", "slew4_joint", "slew5_joint", "slew2_joint" }
local levers = { 0, 0, 0, 0 }
local tips = { 0, 0, 0, 0 }
local shownTip = { 0, 0, 0, 0 }
local trav = { 0, 0 }
local shownTrav = { 0, 0 }
local lockShown = 1
local eco = false
local revsShown = 0

function cab(dt, fresh)
	local k = if fresh then 1 else 1 - math.exp(-dt / tune.lever_s)

	-- the hands, or on a watching game the machine's own motion
	local hands = machine.hands()
	if hands then
		for j, id in CONTROLS do
			levers[j] = hands:lever(id)
		end
		trav[1], trav[2] = hands:travel()
		local pos = hands:range()
		eco = pos == 1
	else
		levers[1] = machine.joint_ask("stick_joint")
		local s = 0
		for _, n in SLEW do
			s += machine.joint_ask(n)
		end
		levers[2] = s / #SLEW   -- the five rings turn together: their mean ask
		levers[3] = machine.joint_ask("boom_joint")
		levers[4] = machine.joint_ask("bucket_joint")
		local ls, rs = machine.track_speed()
		local top = math.max(0.1, machine.top_speed())
		trav[1], trav[2] = ls / top, rs / top
	end

	-- joysticks on the stick axes this player's bindings put each control on
	for j = 1, 4 do
		tips[j] = 0
	end
	for j, id in CONTROLS do
		local axis, sign = machine.stick(id)
		if axis then
			tips[axis] += sign * levers[j]
		end
	end
	for j = 1, 4 do
		shownTip[j] += (math.clamp(tips[j], -1, 1) - shownTip[j]) * k
	end
	stickL:turn(shownTip[1] * tune.lever_deg, shownTip[2] * tune.lever_deg)
	stickR:turn(shownTip[3] * tune.lever_deg, shownTip[4] * tune.lever_deg)
	for j = 1, 2 do
		shownTrav[j] += (math.clamp(trav[j], -1, 1) - shownTrav[j]) * k
	end
	travL:turn(shownTrav[1] * tune.travel_deg)
	travR:turn(shownTrav[2] * tune.travel_deg)

	-- safety lever: raised (hydraulics locked) while the engine is off
	local want = if machine.running() then 0 else 1
	lockShown += (want - lockShown) * (if fresh then 1 else 1 - math.exp(-dt / 0.25))
	lock:turn(lockShown * tune.lock_deg)

	-- main monitor: revs, load bars, work mode
	local rpm = machine.rpm()
	revsShown += (rpm - revsShown) * (if fresh then 1 else 1 - math.exp(-dt / tune.gauge_s))
	local n = math.clamp(math.floor(revsShown / 10 + 0.5) * 10, 0, 9990)
	local d1, d2, d3, d4 = n // 1000, (n // 100) % 10, (n // 10) % 10, n % 10
	setDigit(rpmDigits[1], if d1 > 0 then d1 else nil)
	setDigit(rpmDigits[2], if n >= 100 then d2 else nil)
	setDigit(rpmDigits[3], if n >= 10 then d3 else nil)
	setDigit(rpmDigits[4], d4)
	setBar(loadBar, machine.load())
	setBar(hydBar, machine.pump_load())
	show(modeE, eco)
	show(modeP, not eco)

	-- Co-Pilot: the arm schematic at the real joint angles, and the teeth's height over the ground under the tracks
	local boom = machine.joint("boom_joint")
	local stick = machine.joint("stick_joint")
	local bucket = machine.joint("bucket_joint")
	cpBoom:turn(-boom)
	cpStick:turn(stick)
	cpBkt:turn(bucket)
	local h = math.clamp(teethHeight(boom, stick, bucket), -9.99, 9.99)
	local cm = math.floor(math.abs(h) * 100 + 0.5)
	show(depMinus, h < -0.005)
	setDigit(depDigits[1], cm // 100)
	setDigit(depDigits[2], (cm // 10) % 10)
	setDigit(depDigits[3], cm % 10)
end

-- ======================================================================
-- Fuel gauge, added after the machine's own cab script above, which is unchanged: the
-- cab it defines last is wrapped here. With the mod loader's extended Luau on it shows,
-- at a forward station, the price to fill.
-- ======================================================================
local fuelCabBody = machine.body("frame")
local FUEL_C_EMPTY_DEG, FUEL_C_FULL_DEG = -88, 88
local fuelCheck = 0
local fuelNear = false

local function fuelCLitres(): number
    local s = (machine.joint("fuel_level") - FUEL_C_EMPTY_DEG) / (FUEL_C_FULL_DEG - FUEL_C_EMPTY_DEG)
    return math.clamp(s, 0, 1) * tune.tank_l
end

local function fuelGauge(dt: number, fresh: boolean)
    if loader == nil or loader.gauge == nil then return end
    local l = fuelCLitres()
    -- (the level itself is shown by the render script, in first and third person)
    if world == nil or world.nearest == nil or loader.show == nil then return end
    fuelCheck -= dt
    if fresh or fuelCheck <= 0 then
        fuelCheck = 0.5
        local ok, name, dist = pcall(world.nearest, fuelCabBody:position(), "forward_station")
        fuelNear = ok and name ~= nil and dist ~= nil and dist <= tune.station_m
    end
    if fuelNear and l < tune.tank_l - 0.5 then
        local cost = (tune.tank_l - l) * tune.price_per_l
        pcall(loader.show, "volvo_fuel", string.format("Hold Refuel: $%.2f to fill", cost), 0.5)
    end
end

local fuelOriginalCab = cab
function cab(dt, fresh)
    fuelOriginalCab(dt, fresh)
    fuelGauge(dt, fresh)
end
