--!strict
-- RGC skip hoist hopper, step script. It is an attachment standing by itself, so it has no engine and no buttons.
--  * What is dumped in the block bay is taken (crusher_rocks.grains) and sold at the game's own price (world.add_money).
--    The skip runs up and down its rails meanwhile, for the look. Nothing is stored.
--  * A machine that stands under the gate for START_S has the chosen load bought and poured into it (crusher_rocks.belt).
--    Driving off stops it. The lane must be clear for a moment before the next load.
--  * Three plates at the right side: stand on one to change the material, the load size, or turn the automatic load off.
-- It needs the loader's extended Luau and the crusher_rocks code mod, and money moves only on the host's game: where any
-- of that is missing it takes and pours nothing and says why. What it has to say goes in values, for the render script.
local PRICE: { [string]: number } = {
	sand = 30, gravel = 40, clay = 10, asphalt = 10, rock = 50, roadmix = 40, concrete = 10, duff = 10,
	topsoil = 10, moraine = 10, dirt = 10, quartz = 550, quartz_gravel = 550, rusty_ore = 200, blue_ore_2 = 600,
	rusty_ore_2 = 200, space_gravel = 550, blue_ore = 200, blue_ore_3 = 200, ice = 0, snow = 0,
}
local OTHER_PRICE = 10
local SELLS = { "gravel", "sand", "roadmix", "topsoil", "dirt", "clay", "moraine" }     -- what it sells back
local SIZES = { 20, 25, 30, 0, 4, 8, 12, 16 }      -- m3, 0 until the truck drives off
-- The figures to change by hand: an attachment may have no [tune].
local PAY, BUY = 1.0, 1.0          -- times the game's price: what it pays and what it charges
local CALLS = 3                    -- the code mod keeps one request a tick; a call hands back one material of what it took
local TAKE = 96                    -- v8: how fast the bay empties: grains a tick (0.00125 m3 each), about 7 m3/s
local START_S = 3.0                -- how long a truck stands under the gate before it loads
local PAD_S, PAD_AGAIN_S = 0.6, 1.5        -- standing on a plate: the first change, and the next ones

local sizePick, matPick, manual = machine.value("size_pick"), machine.value("mat_pick"), machine.value("manual")
local skip, note, boughtV = machine.value("skip"), machine.value("note"), machine.value("bought")
local sales, soldM3V, soldKV = machine.value("sales"), machine.value("sold_m3"), machine.value("sold_k")
local frame = machine.body("frame")

local HEAD_Y = 4.4                 -- a machine is looked for under the gate from here down to LOW_Y
local STEP_Y, LOW_Y = 0.15, 1.0
-- the bay and the pocket behind its grate, where what is dumped is taken
local X0, X1, Y0, Y1, Z0, Z1 = 4.50, 10.95, -0.60, 1.70, -3.0, 3.0     -- v8: from under the floor plate up
-- the skip's round, in seconds: up, tip over, hang, back, down, wait
local UP_S, TIP_S, HANG_S, DOWN_S, WAIT_S = 4.0, 0.8, 0.7, 3.2, 1.0
-- v9: three short chutes in the gate, one behind the other along the lane: z. They run straight down, all but 3 cm, and
-- move to and fro by SWEEP, so the load lies in a long low heap and not in one tall cone
local CHUTES = { -0.80, 0.0, 0.80 }
local SWEEP, SWEEP_S = 0.36, 4.0
local sweepT = 0
local CH_Z0, CH_Y0, CH_Z1, CH_Y1 = -0.015, 5.45, 0.015, 5.00
local CH_SPEED = 2.0

-- the plates: their x, half size and z
local PAD_X, PAD_H = -5.00, 0.50
local PADS = { 1.75, 0.0, -1.75 }

local slot: number? = nil
local slotWait = 0
local round = 0
local bought, owed, dry = 0, 0, 0
local loading, armed = false, true
local buyName, buyId = "gravel", -1
local probeY, sinceHit, stood = HEAD_Y, math.huge, 0
local soldM3, soldCash, quiet = 0, 0, 0
local lastWhy = ""
local padWait, onPad, padFor = 0, 0, 0
local padV = machine.value("pad")     -- v10: the plate someone stands on, for the readout's light
local noteFor = 0

local function log(text: string)
	if loader ~= nil and loader.log ~= nil then loader.log("skip hopper: " .. text) end
end

local function say(code: number, seconds: number)
	note:set(code)
	noteFor = seconds
end

local function cost(name: string): number
	return (PRICE[name] or OTHER_PRICE) * BUY
end

-- Why it cannot trade: a note's code, or 0 when it can.
local function why(): number
	if loader == nil or world == nil or world.add_money == nil or world.machines == nil then return 14 end
	if crusher_rocks == nil or crusher_rocks.belt == nil then return 13 end
	if loader.is_host ~= nil and not loader.is_host() then return 12 end
	return 0
end

local function openSlot(dt: number)
	slotWait -= dt
	if slot ~= nil or slotWait > 0 then return end
	slotWait = 1
	local p = frame:position()
	local okn, n = pcall(crusher_rocks.name, p.x, p.y, p.z, 0)
	local ok, s = pcall(crusher_rocks.open, "bigdig_hopper_" .. tostring(if okn and n then n else 0))
	if ok and s then slot = s end
end

local function materialId(name: string): number?
	local ok, id = pcall(crusher_rocks.material, name)
	return if ok and type(id) == "number" and id >= 0 then id else nil
end

-- Where the skip is t seconds into its round: 0 the foot, 1 the top, 1.2 tipped.
local function skipAt(t: number): number
	if t < UP_S then
		local k = t / UP_S
		return k * k * (3 - 2 * k)
	end
	t -= UP_S
	if t < TIP_S then return 1 + 0.2 * t / TIP_S end
	t -= TIP_S
	if t < HANG_S then return 1.2 end
	t -= HANG_S
	if t < TIP_S then return 1.2 - 0.2 * t / TIP_S end
	t -= TIP_S
	if t < DOWN_S then
		local k = 1 - t / DOWN_S
		return k * k * (3 - 2 * k)
	end
	return 0
end

-- The skip goes round while the bay is being emptied, and always finishes the round it is on.
local function hoist(dt: number, busy: boolean)
	if round > 0 or busy then
		round += dt
		if round >= UP_S + 2 * TIP_S + HANG_S + DOWN_S + WAIT_S then round = 0 end
		skip:set(skipAt(round))
	end
end

-- v6: dumped dirt that comes to rest before it is taken turns to ground, under the floor plate too. While the bay is idle
-- the height of every ground cell in it is kept; after a dump what stands over that height is dug off and sold as well.
-- Nothing is ever dug under the height a cell had before the dump: terrain.height lags its edits, so a cell is looked at
-- again only on a later pass, and one whose height did not drop after a dig is left alone.
local hasGround = terrain ~= nil and terrain.height ~= nil and terrain.dig ~= nil and terrain.material ~= nil
local CELL, ONE_CELL = 0.25, 0.13     -- m: the ground's cells, and a dig radius that reaches one alone
local CELLS_A_TICK = 5
local STREAM = 0.01                   -- m3 a tick: less is a stray grain, which holds nothing up
local PASS_S, CLEAN_S = 4.0, 25.0     -- between two passes, and how long after a dump they go on
local STAND, MOST = 0.01, 0.5         -- m: left standing, and the most a dig takes
local cellX, cellZ = table.create(480, 0), table.create(480, 0)
local before, dugAt = table.create(480, 0), table.create(480, 0)     -- the height before the dump; the height at the last dig
local nCells, known, at = 0, 0, 0
local layPos, layFwd = nil :: vector?, nil :: vector?
local layU, layV = 0, 0
local seen: { [number]: boolean }? = nil
local dirty, passing, passWait, passes = false, false, 0, 0
local settledM3 = 0
local held = 0                        -- how long what was taken has waited to be paid
local passM3, topOver = 0, 0
local lastM3, lastCash = 0, 0         -- v10: the sale on the readout, with what the clean-up finds of it later

-- The bay's ground cells, found a few at a time where the hopper stands: the bay, and the pocket behind the grate.
local function layCells()
	if seen == nil then return end
	local r, f = frame:right(), frame:forward()
	local o = frame:position()
	for _ = 1, 8 do
		local x, z = X0 + 0.15 + layU * 0.2, Z0 + 0.1 + layV * 0.2
		if x < 7.4 and math.abs(z) > 0.85 then
			-- a wall or open ground
		else
			local w = o - r * x + f * z
			local i, j = math.floor(w.x / CELL), math.floor(w.z / CELL)
			local key = (i % 4096) * 4096 + j % 4096
			if not seen[key] and nCells < 480 then
				seen[key] = true
				nCells += 1
				cellX[nCells], cellZ[nCells] = (i + 0.5) * CELL, (j + 0.5) * CELL
			end
		end
		layV += 1
		if Z0 + 0.1 + layV * 0.2 > Z1 - 0.05 then
			layV = 0
			layU += 1
			if X0 + 0.15 + layU * 0.2 > X1 - 0.05 then
				seen = nil
				return
			end
		end
	end
end

local function ground(dt: number, got: number)
	if not hasGround then return end
	local o, f = frame:position(), frame:forward()
	if layPos == nil or layFwd == nil or vector.magnitude(o - layPos) > 0.20 or vector.magnitude(f - layFwd) > 0.02 then
		layPos, layFwd, layU, layV, seen = o, f, 0, 0, {}
		nCells, known, at, dirty, passing = 0, 0, 0, false, false
	end
	if seen ~= nil then
		layCells()
		return
	end
	if got >= STREAM then
		if not dirty then
			dirty, passes = true, 0
			for i = 1, nCells do dugAt[i] = 0 end
		end
		passing, passWait, at = false, 0, 0
		return
	end
	if dirty and not passing then
		if quiet >= CLEAN_S then
			dirty, at = false, 0
			return
		end
		passWait -= dt
		if quiet >= 1.5 and passWait <= 0 then passing, at = true, 0 end
		return
	end
	for _ = 1, CELLS_A_TICK do
		at += 1
		if at > nCells then
			at = 0
			if passing then
				passing, passWait = false, PASS_S
				passes += 1
				log(string.format("ground pass %d: %d cells, highest %.2f m over what it was, %.2f m3 dug", passes, nCells, topOver, passM3))
				passM3, topOver = 0, 0
			end
			return
		end
		local x, z = cellX[at], cellZ[at]
		local h = terrain.height(x, z)
		if h == nil then
			-- no ground there
		elseif not dirty then
			before[at] = if at <= known then math.min(before[at], h) else h     -- never creeps up, dump by dump
			known = math.max(known, at)
		elseif at <= known then
			local over = h - before[at]
			local last = dugAt[at]
			topOver = math.max(topOver, over)
			if over > STAND and (last == 0 or h < last - 0.005) then
				local name = terrain.material(x, h - 0.02, z)
				local ok, v = pcall(terrain.dig, x, z, ONE_CELL, math.min(MOST, over))
				dugAt[at] = h
				local m3 = if ok and type(v) == "number" then math.abs(v) else 0
				soldM3 += m3
				settledM3 += m3
				passM3 += m3
				soldCash += m3 * (PRICE[name or ""] or OTHER_PRICE) * PAY
			end
		end
	end
end

-- Sell what lies in the bay and its pocket; what was taken is paid once it stops coming.
local function sell(dt: number)
	-- v5: measured from the bay's own middle, so the box is the same whichever way the call counts x
	local cx, hx = (X0 + X1) / 2, (X1 - X0) / 2
	local p, u, f = frame:position() - frame:right() * cx, frame:up(), frame:forward()
	local got = 0
	for _ = 1, CALLS do
		local ok, name, _, m3 = pcall(crusher_rocks.grains, slot, p.x, p.y, p.z, u.x, u.y, u.z, f.x, f.y, f.z,
			-hx, Y0, Z0, hx, Y1, Z1, Y1, -hx, Z0, hx, Z1, Y1, TAKE)
		if not ok then
			if lastWhy ~= "grains" then log("the grains call refused: " .. tostring(name)) end
			lastWhy = "grains"
			break
		end
		if not name or (m3 or 0) <= 0 then break end
		got += m3
		soldCash += m3 * (PRICE[name] or OTHER_PRICE) * PAY
	end
	soldM3 += got
	quiet = if got >= STREAM then 0 else quiet + dt
	held = if soldM3 > 0 then held + dt else 0
	ground(dt, got)
	local swept = not dirty or (not passing and passes > 0)      -- the first pass over the ground is counted in
	if soldM3 > 0 and ((quiet >= 1.5 and swept and (soldM3 >= 0.1 or held > 15)) or soldM3 >= 200) then
		world.add_money(soldCash)
		if soldM3 >= 0.1 then
			if soldM3 >= 1 or not dirty then lastM3, lastCash = 0, 0 end
			lastM3 += soldM3
			lastCash += soldCash
			soldM3V:set(lastM3)
			soldKV:set(lastCash / 1000)
			sales:set((sales:get() + 1) % 1000)
			log(string.format("sold %.1f m3 for $%.0f, %.1f m3 of it settled", soldM3, soldCash, settledM3))
		end
		soldM3, soldCash, settledM3 = 0, 0, 0
	end
end

local function settle()
	if owed > 0 then
		world.add_money(-owed)
		owed = 0
	end
end

-- Pour up to `most` m3 of the bought material out of the gate; what the chutes took is charged.
local function buy(dt: number, on: boolean, most: number, speed: number)
	local p, r, u, f = frame:position(), frame:right(), frame:up(), frame:forward()
	local n = vector.normalize(f * (CH_Y0 - CH_Y1) + u * (CH_Z1 - CH_Z0))     -- square to the chutes' run
	local ux, uy, uz = n.x, n.y, n.z
	sweepT = (sweepT + dt) % SWEEP_S
	local to = SWEEP * (4 * math.abs(sweepT / SWEEP_S - 0.5) - 1)     -- at an even pace from end to end
	for k, z in CHUTES do
		local a = p + u * CH_Y0 + f * (z + to + CH_Z0)
		local b = p + u * CH_Y1 + f * (z + to + CH_Z1)
		local give = if on then math.min(0.5, math.max(0, most)) else 0
		local ok, took, _, _, _ = pcall(crusher_rocks.belt, slot, k - 1, a.x, a.y, a.z, b.x, b.y, b.z, ux, uy, uz, 0.14,
			speed, dt, 1, if give > 0 then buyId else -1, give, 0.05, 0.35, (a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2)
		if not ok then
			if lastWhy ~= "belt" then log("the belt call refused: " .. tostring(took)) end
			lastWhy = "belt"
			return
		end
		if give > 0 and (took or 0) > 0 then
			bought += took
			most -= took
			owed += took * cost(buyName)
			dry = 0
		end
	end
	if on then dry += dt end
	if owed >= 200 then settle() end
end

-- Is a machine under the gate? A level slab is tried at a few heights each tick, down to LOW_Y.
local function look(dt: number)
	sinceHit += dt
	stood = if sinceHit < 0.5 then stood + dt else 0
	for _ = 1, 3 do
		local p = vector.create(0, probeY, 0)
		if probeY < LOW_Y or frame:height(p) < LOW_Y then
			probeY = HEAD_Y
		else
			probeY -= STEP_Y
			if frame:bears(p, 0.8, 0.8) then sinceHit = 0 end
		end
	end
end

-- Which plate someone stands on, 0 none. Every player on foot is among the site's machines.
local function plate(): number
	local o, r, u, f = frame:position(), frame:right(), frame:up(), frame:forward()
	for _, m in world.machines() do
		local d = m.position - o
		local x = -vector.dot(d, r)
		if math.abs(x - PAD_X) < PAD_H then
			local y, z = vector.dot(d, u), vector.dot(d, f)
			if y > -0.5 and y < 2.5 then
				for k, pz in PADS do
					if math.abs(z - pz) < PAD_H then return k end
				end
			end
		end
	end
	return 0
end

local function plates(dt: number)
	padWait -= dt
	if padWait <= 0 then
		padWait = 0.2
		local k = plate()
		if k ~= onPad then
			onPad, padFor = k, PAD_AGAIN_S - PAD_S
			padV:set(k)
		end
	end
	if onPad == 0 then return end
	padFor += dt
	if padFor < PAD_AGAIN_S then return end
	padFor = 0
	if onPad == 3 then
		manual:set(1 - manual:get())
	elseif loading then
		return
	elseif onPad == 2 then
		sizePick:set((sizePick:get() + 1) % #SIZES)
	else
		for _ = 1, #SELLS do
			matPick:set((matPick:get() + 1) % #SELLS)
			if materialId(SELLS[matPick:get() + 1]) then break end
		end
	end
end

local function finish(code: number)
	settle()
	loading, armed = false, false
	say(code, 6)
	log(string.format("%s: %.1f m3 for $%.0f, note %d", buyName, bought, bought * cost(buyName), code))
end

local function begin(size: number)
	buyName = SELLS[matPick:get() + 1] or "gravel"
	armed = false
	local id = materialId(buyName)
	local money = world.money()
	if id == nil then
		say(11, 8)
	elseif money ~= nil and money < cost(buyName) * (if size == 0 then 10 else size) then
		say(10, 8)
	else
		buyId, loading, bought, dry = id, true, 0, 0
		boughtV:set(0)
	end
end

function step(dt: number)
	local cannot = why()
	if cannot > 0 then
		say(cannot, 1)
		return
	end
	noteFor -= dt
	if noteFor <= 0 then note:set(0) end
	openSlot(dt)
	if slot == nil then return end

	plates(dt)
	sell(dt)
	hoist(dt, soldM3 > 0.05)
	look(dt)

	local size = SIZES[sizePick:get() + 1] or 20
	local under = sinceHit < 0.5
	if sinceHit > 1.0 then armed = true end
	if loading and manual:get() > 0.5 then
		finish(5)
	elseif loading then
		buy(dt, under, if size == 0 then 500 - bought else size - bought, if under then CH_SPEED else 0)
		boughtV:set(bought)
		say(if under then 2 else 3, 1)
		if bought >= (if size == 0 then 500 else size) - 0.02 then
			finish(4)
		elseif dry > 5 then
			finish(6)
		elseif sinceHit > 4 then
			finish(5)
		end
	elseif armed and under and manual:get() < 0.5 then
		if stood >= START_S then begin(size) else say(1, 0.5) end
	elseif not under then
		buy(dt, false, 0, 0)
	else
		buy(dt, false, 0, CH_SPEED)          -- the last of it runs off the chutes into the truck
	end
end
