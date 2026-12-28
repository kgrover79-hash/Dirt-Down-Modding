--!strict
-- RGC skip hoist hopper, render script: the skip, the sheave and the winch drum, and, on the screen of each player near it,
-- what it is set to and doing. All of it comes from the values the step script sets, so every player's game shows the same.
local SELLS = { "gravel", "sand", "roadmix", "topsoil", "dirt", "clay", "moraine" }     -- what it sells back
local SIZES = { 20, 25, 30, 0, 4, 8, 12, 16 }      -- m3, 0 until the truck drives off
local COST: { [string]: number } = { gravel = 40, sand = 30, roadmix = 40 }     -- the rest 10
local NOTES = {
[2] = "Loading", [3] = "Waiting for the truck to come back",
	[4] = "Loaded: pull out to free the lane", [5] = "The truck left: load stopped", [6] = "The gate is blocked: load stopped",
	[10] = "Not enough money for that load", [11] = "This site has none of that: pick another material",
	[12] = "Only a hopper the host ordered can buy and sell", [13] = "It needs the crusher_rocks code mod",
	[14] = "It needs the mod loader's extended Luau",
}
local NEAR = 30.0

local frame = machine.body("frame")
local skip, sheave, drum = machine.part("skip"), machine.part("sheave"), machine.part("drum")
local at, sizePick, matPick = machine.value("skip"), machine.value("size_pick"), machine.value("mat_pick")
local manual, note, bought = machine.value("manual"), machine.value("note"), machine.value("bought")
local sales, soldM3, soldK = machine.value("sales"), machine.value("sold_m3"), machine.value("sold_k")
local pad = machine.value("pad")
local UP = vector.create(-0.19711, 0.98038, 0)          -- the way up the rails
local ACROSS = vector.create(0, 0, 1)
local TRAVEL, TIP = 10.0, 105.0
local shown, tellIn, lastSale, saleFor = 0.0, 0.0, -1, 0.0

local function tell()
	if loader == nil or loader.show == nil or loader.player_pos == nil then return end
	local me = loader.player_pos()
	if me == nil or vector.magnitude(me - frame:position()) > NEAR then return end
	local mat = SELLS[matPick:get() + 1] or "gravel"
	local size = SIZES[sizePick:get() + 1] or 20
	local n = note:get()
	local text = NOTES[n]
	if n == 1 then                                          -- v10: the rest stands on the readout; a driver can not see it
		text = string.format("Loading in a moment: %s, %s, $%d a m3", mat, if size == 0 then "no limit" else string.format("%d m3", size), COST[mat] or 10)
	end
	if text then
		if n >= 2 and n <= 6 then text = string.format("%s, %.1f m3 so far", text, bought:get()) end
		loader.show("rgc_hopper_load", text, 0.6)
	end
	if saleFor > 0 then
		loader.show("rgc_hopper_sale", string.format("Sold %.1f m3 for $%.0f", soldM3:get(), soldK:get() * 1000), 0.6)
	end
end

-- v10: the readout. A part that is not to be read stands behind the face, one that is on it.
local HIDE, SHOW = vector.create(0.06, 0, 0), vector.create(0, 0, 0)
-- v11: the game lets a part be moved only inside render, so they are hidden there, a few a frame, before anything is shown
local toHide, hidden = table.create(120) :: { any }, 0
local function row(name: string, n: number): { any }
	local t = table.create(n)
	for i = 1, n do
		t[i] = machine.part(name .. i)
		table.insert(toHide, t[i])
	end
	return t
end
local matWords, sizeWords, autoWords, lamps = row("ro_mat_", 7), row("ro_size_", 8), row("ro_auto_", 2), row("ro_lamp_", 3)
local wordAt: { [any]: number } = {}
local function pick(t: { any }, i: number)
	local was = wordAt[t] or 0
	if was == i then return end
	if was > 0 then t[was]:slide(HIDE) end
	if t[i] then t[i]:slide(SHOW) end
	wordAt[t] = if t[i] then i else 0
end

-- which bars of a digit are lit, a to g as bits; 0 for a blank
local BARS = { 63, 6, 91, 79, 102, 109, 125, 7, 127, 111 }
local function digits(name: string, n: number): { any }
	local t = table.create(n)
	for i = 1, n do
		local d = { lit = 0, part = table.create(7) }
		for k = 1, 7 do
			d.part[k] = machine.part("ro_" .. name .. i .. string.sub("abcdefg", k, k))
			table.insert(toHide, d.part[k])
		end
		t[i] = d
	end
	return t
end
local loadedAt, soldAt, cashAt = digits("l", 4), digits("s", 4), digits("d", 5)
-- Shows the whole number v, blank ahead of its first figure but for the last `keep`; only the bars that change are moved.
local function number(t: { any }, v: number, keep: number)
	v = math.clamp(math.floor(v + 0.5), 0, 10 ^ #t - 1)
	for i = #t, 1, -1 do
		local want = if v > 0 or #t - i < keep then BARS[v % 10 + 1] else 0
		v //= 10
		local d = t[i]
		if d.lit ~= want then
			local change = bit32.bxor(d.lit, want)
			for k = 1, 7 do
				local bit = bit32.lshift(1, k - 1)
				if bit32.band(change, bit) ~= 0 then
					d.part[k]:slide(if bit32.band(want, bit) ~= 0 then SHOW else HIDE)
				end
			end
			d.lit = want
		end
	end
end
local readIn, turn = 0.0, 0
local function readout(dt: number)
	if hidden < #toHide then
		for _ = 1, 30 do
			hidden += 1
			toHide[hidden]:slide(HIDE)
			if hidden == #toHide then break end
		end
		return
	end
	pick(lamps, pad:get())
	readIn -= dt
	if readIn > 0 then return end
	readIn = 0.05
	turn = (turn + 1) % 4                                   -- one part of it at a time
	if turn == 0 then
		pick(matWords, matPick:get() + 1)
		pick(sizeWords, sizePick:get() + 1)
		pick(autoWords, if manual:get() > 0.5 then 2 else 1)
	elseif turn == 1 then
		number(loadedAt, bought:get() * 10, 2)
	elseif turn == 2 then
		number(soldAt, soldM3:get() * 10, 2)
	else
		number(cashAt, soldK:get() * 1000, 1)
	end
end

function render(dt: number)
	readout(dt)
	shown += (at:get() - shown) * math.min(1, dt * 12)      -- smooth on a watching game too
	local s = math.clamp(shown, 0, 1)
	skip:slide(UP * ((s - 0.5) * TRAVEL))
	skip:spin(math.clamp((shown - 1) / 0.2, 0, 1) * TIP, ACROSS)
	sheave:spin(math.deg(s * TRAVEL / 0.9) % 360, ACROSS)
	drum:spin(math.deg(s * TRAVEL / 0.27) % 360, ACROSS)
	local n = sales:get()
	if n ~= lastSale then
		saleFor = if lastSale >= 0 then 8 else 0
		lastSale = n
	end
	saleFor -= dt
	tellIn -= dt
	if tellIn <= 0 then
		tellIn = 0.25
		tell()
	end
end
