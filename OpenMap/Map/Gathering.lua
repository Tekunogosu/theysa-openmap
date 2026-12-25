--------------------------------------------------------------------------------
-- Herbs, ore veins and fishing pools on the world map, where you've gathered them (OpenMapDB:
-- worldmap -> gathered, every character's). Nothing is shipped: a spot is there once you've been.
--   herbs, ore   a gathering cast, then loot from an object of the world: marked where you stand
--   pools        the game never says a catch came from a pool: its loot's source is the bobber, as in
--                open water. So a catch counts as a pool's when you moused over one shortly before the cast
--                or during it, and is marked where the bobber lands, about CAST_REACH ahead of you
-- Each kind is a pin set, made the first time it shows; a new spot adds its own pin only. With "Only the zone
-- you're in" the sets have that zone's spots alone, and are made again once you're in another.
-- WoW Forever's toc only.
--------------------------------------------------------------------------------

local _, ns = ...
local S = ns.MapStitch
local mod = ns:GetModule("worldmap")
local Safe = ns.Safe
local L = ns.L

local CAST_WAIT = 10            -- seconds from a herb or ore cast to its loot, at the most
local FISH_WAIT = 45            -- ... and from a fishing cast (the bobber is out for up to 30)
local POOL_SEEN = 30            -- seconds before a fishing cast a pool moused over still counts
local CAST_REACH = 17           -- yards ahead of you the bobber lands, about
local BOBBER = 35591            -- the bobber's object ID
local AVERAGE = 10              -- a spot is the average of its latest gatherings, about this many
local SAME_VISIT = 120          -- seconds: gathered again this soon is the same visit (a vein's next hit, a pool's next catch)
local SHOW_FROM = 4             -- the zoom the icons show from

local function Icon(name)
	return { texture = "Interface\\Icons\\" .. name, coords = { 0.08, 0.92, 0.08, 0.92 }, size = 16 }
end

-- skill: its skill line's ID
-- near: yards within which a gathering is a known spot's (you stand on any side of a node; a pool's place is a guess)
local KINDS = {
	{ key = "herb", name = L["Herbs"], near = 12, look = Icon("Trade_Herbalism"), subclass = 9, skill = 182 },
	{ key = "ore", name = L["Ore veins"], near = 12, look = Icon("Trade_Mining"), subclass = 7, skill = 186 },
	{ key = "fish", name = L["Fishing pools"], near = 25, look = Icon("Trade_Fishing"), skill = 356 },
}
mod.GATHERING = KINDS
local byKey = {}
for _, k in ipairs(KINDS) do byKey[k.key] = k end

mod.defaults.gathered = {}      -- continent -> { { kind, id, name, icon, x, y, n, count, last, pools, zone }, ... } (x, y: UnitPosition's yards)
mod.defaults.gathering = { herb = true, ore = true, fish = true }
mod.defaults.gatheringOn = true     -- any of them at all (the button on the map)
mod.defaults.gatheringHere = true   -- only the zone you're in

--------------------------------------------------------------------------------
-- The spots
--------------------------------------------------------------------------------

local pinOf = {}                -- spot -> its pin

local function Nearest(list, kind, x, y, id, name)
	local best, bestD = nil, byKey[kind].near ^ 2
	for _, spot in ipairs(list) do
		-- (several kinds of pool take turns at one place; herbs and veins of different kinds are each their own)
		if spot.kind == kind and (kind == "fish" or (id and spot.id == id) or (not id and spot.name == name)) then
			local d = (spot.x - x) ^ 2 + (spot.y - y) ^ 2
			if d <= bestD then best, bestD = spot, d end
		end
	end
	return best
end

local Draw, PlayerZone          -- (below)

-- one gathering at a place: the spot it belongs to, and whether that's a new one
local function Record(kind, cont, x, y, id, name, icon)
	local gathered = mod.db.gathered
	local list = gathered[cont]
	if not list then list = {} gathered[cont] = list end
	local spot = Nearest(list, kind, x, y, id, name)
	local new = not spot
	local now = time()
	if new then
		spot = { kind = kind, id = id, x = x, y = y, n = 1, count = 1 }
		list[#list + 1] = spot
	else
		local n = math.min(spot.n, AVERAGE - 1)
		spot.x, spot.y, spot.n = (spot.x * n + x) / (n + 1), (spot.y * n + y) / (n + 1), n + 1
		if now - spot.last > SAME_VISIT then spot.count = spot.count + 1 end
	end
	spot.name, spot.icon, spot.last = name, icon or spot.icon, now
	spot.zone = PlayerZone() or spot.zone
	if kind == "fish" then
		spot.pools = spot.pools or {}
		spot.pools[name] = true
	end
	Draw(cont, spot)
	return spot, new
end

local function Forget(cont, spot)
	local list = mod.db.gathered[cont]
	for i, other in ipairs(list) do
		if other == spot then table.remove(list, i) break end
	end
	local pin = pinOf[spot]
	pinOf[spot] = nil
	if pin then S.RemovePin(S.GetPinSet("gather_" .. spot.kind), pin) end
end

--------------------------------------------------------------------------------
-- On the map
--------------------------------------------------------------------------------

local WORLD_ZONE = Enum.UIMapType and Enum.UIMapType.Zone or 3
local onlyZone = false          -- the zone the sets are made for (0: none known yet); false: every zone
local lastZone                  -- the zone you were last in, kept inside a dungeon

-- a city's spots are its zone's: they're one place to a gatherer
local function ZoneOf(mapID)
	return ns.MapCityZones and ns.MapCityZones[mapID] or mapID
end

-- the zone you're in, as the game has it (a cave's or another small map's is the zone round it); nil in an instance
PlayerZone = function()
	if Safe.Call(IsInInstance) ~= false then return end
	local mapID = Safe.Value(Safe.Call(C_Map.GetBestMapForUnit, "player"))
	for _ = 1, 5 do
		local info = mapID and Safe.Call(C_Map.GetMapInfo, mapID)
		if not info then return end
		if info.mapType <= WORLD_ZONE then return ZoneOf(mapID) end
		mapID = info.parentMapID
	end
end

-- a spot's zone: where you were when you gathered it, else (one saved before that was kept) the map's at its place
local zoneAt = setmetatable({}, { __mode = "k" })
local function SpotZone(spot, u, v)
	if spot.zone then return spot.zone end
	if not zoneAt[spot] then
		local chain = S.ChainAt(u, v)
		zoneAt[spot] = ZoneOf(chain[#chain])
	end
	return zoneAt[spot]
end

local looks = {}                -- an item's icon -> its look

local function SpotLook(spot)
	if not spot.icon then return byKey[spot.kind].look end
	local look = looks[spot.icon]
	if not look then
		look = Icon("")
		look.texture = spot.icon
		looks[spot.icon] = look
	end
	return look
end

local function PinEnter(pin)
	local spot = pin.data
	GameTooltip:SetOwner(pin, "ANCHOR_RIGHT")
	GameTooltip:AddLine(spot.name, 1, 0.82, 0)
	local others = {}
	for pool in pairs(spot.pools or {}) do
		if pool ~= spot.name then others[#others + 1] = pool end
	end
	table.sort(others)
	for _, pool in ipairs(others) do GameTooltip:AddLine(pool, 1, 1, 1) end
	GameTooltip:AddLine(L["Times gathered here: %d"]:format(spot.count), 0.8, 0.8, 0.8)
	GameTooltip:AddLine(L["Alt-click: delete it"], 0.6, 0.6, 0.6)
	GameTooltip:Show()
end

local function PinClick(pin)
	if not IsAltKeyDown() then return end
	GameTooltip_Hide()
	Forget(pin.gatherCont, pin.data)
end

Draw = function(cont, spot)
	local set = S.GetPinSet("gather_" .. spot.kind)
	if not set or set.build then return end        -- (not shown yet: drawn with the rest when it is)
	if pinOf[spot] then S.RemovePin(set, pinOf[spot]) pinOf[spot] = nil end
	local u, v = S.FromYards(cont, spot.x, spot.y)
	if not u then return end                       -- (a continent that isn't on the stitched world)
	if onlyZone and SpotZone(spot, u, v) ~= onlyZone then return end
	local pin = S.AddPin(set, u, v, SpotLook(spot), spot)
	pin.gatherCont = cont
	pin.OnClick = PinClick
	pin:SetScript("OnEnter", PinEnter)
	pin:SetScript("OnLeave", GameTooltip_Hide)
	pinOf[spot] = pin
end

-- shows / hides each kind; made again if the zone they're for isn't the one now
function mod:RefreshGathering()
	if not S.IsBuilt() then return end
	lastZone = PlayerZone() or lastZone
	local zone = mod.db.gatheringHere and (lastZone or 0)
	local remake = zone ~= onlyZone
	onlyZone = zone
	for _, k in ipairs(KINDS) do
		local key = "gather_" .. k.key
		local set = S.GetPinSet(key)
		if set and remake then
			S.ClearPinSet(set)
			for spot in pairs(pinOf) do
				if spot.kind == k.key then pinOf[spot] = nil end
			end
		end
		if not set or remake then
			set = set or S.PinSet(key, SHOW_FROM, 1)
			set.build = function()
				for cont, list in pairs(mod.db.gathered) do
					for _, spot in ipairs(list) do
						if spot.kind == k.key then Draw(cont, spot) end
					end
				end
			end
		end
		S.SetPinSetOn(set, mod.db.gatheringOn and mod.db.gathering[k.key])
	end
end

-- the kinds this character has the skill for on, the others off (one with none of them: left as they are)
function mod:GatheringByProfession()
	local has, any = {}, false
	for _, k in ipairs(KINDS) do
		local _, rank = Safe.Skill(k.skill)
		has[k.key] = rank ~= nil
		any = any or has[k.key]
	end
	if not any then
		ns:Print(L["No Herbalism, Mining or Fishing found on this character: nothing changed."])
		return
	end
	for key, on in pairs(has) do mod.db.gathering[key] = on end
	mod:RefreshGathering()
end

--------------------------------------------------------------------------------
-- What you gather
--------------------------------------------------------------------------------

-- every rank's spell; a cast is known by its name too, for a rank that isn't here. "open": the game's
-- Opening (chests, quest objects), whose loot isn't the last herb's
local SPELLS = {
	herb = { 2366, 2368, 3570, 11993 },
	ore = { 2575, 2576, 3564, 10248 },
	fish = { 7620, 7731, 7732, 18248 },
	open = { 3365, 6478 },
}
local kindOfID, kindOfName

local function SpellName(id)
	return Safe.Call(C_Spell and C_Spell.GetSpellName or GetSpellInfo, id)
end

local function CastKind(id)
	if not kindOfID then
		kindOfID, kindOfName = {}, {}
		for kind, ids in pairs(SPELLS) do
			for _, spell in ipairs(ids) do
				kindOfID[spell] = kind
				local name = SpellName(spell)
				if name then kindOfName[name] = kind end
			end
		end
	end
	local name = SpellName(id)
	return kindOfID[id] or (name and kindOfName[name])
end

-- where you are in the open world: continent, and yards north and west; nil in an instance, or where the game won't say
local function Here()
	if Safe.Call(IsInInstance) ~= false then return end
	local ok, x, y, _, cont = pcall(UnitPosition, "player")
	if not ok or not Safe.Finite(x, y, cont) or (x == 0 and y == 0) then return end
	return cont, x, y
end

-- parts of the pools' names in the game, as it writes them in each language (Italian has the English ones)
local POOL_NAMES = {
	enUS = { "School", "Swarm", "Floating Wreckage", "Floating Debris", "Oil Spill", "Elemental Water" },
	deDE = { "chwarm", "Treibende Wrackteile", "Schwimmende Trümmer", "Ölfleck" },
	esES = { "anco de ", "anco superior de ", "Restos flotando", "Restos de un naufragio", "Vertido de petróleo" },
	frFR = { "Banc d", "Débris flottants", "Nappe de pétrole" },
	koKR = { " 떼", "표류하는 ", "떠다니는 기름" },
	ptBR = { "Cardume", "Destroços Flutuantes", "Derramamento de Óleo" },
	ruRU = { "Косяк", "Стайка", "Плавающий мусор", "Плавающие обломки", "Обломки в воде", "Нефтяное пятно" },
	zhCN = { "鱼群", "鳗群", "可口鱼", "漂浮的", "油井" },
	zhTW = { "魚群", "漂浮", "油井" },
}
POOL_NAMES.esMX = POOL_NAMES.esES
local poolNames = POOL_NAMES[GetLocale()] or POOL_NAMES.enUS

local function IsPoolName(name)
	for _, part in ipairs(poolNames) do
		if name:find(part, 1, true) then return true end
	end
	return false
end

local pool                      -- the pool last moused over: { name, at = when it was last under the mouse, under = it still is }

-- an object of the world under the mouse (never an item: an Oily Blackmouth in your bags isn't a pool)
local function ObjectTooltip(tooltip, data)
	if tooltip ~= GameTooltip or Safe.IsSecret(data) or type(data) ~= "table" then return end
	local lines = Safe.Value(data.lines)
	local title = type(lines) == "table" and Safe.Value(lines[1])
	local name = type(title) == "table" and Safe.Value(title.leftText)
	if type(name) == "string" and IsPoolName(name) then pool = { name = name, at = GetTime(), under = true } end
end

local function TooltipCleared()
	if pool and pool.under then pool.at, pool.under = GetTime(), false end
end

local function PoolSince(at)
	if pool and (pool.under and GameTooltip:IsShown() or pool.at >= at) then return pool.name end
end

local cast                      -- the gathering cast waiting for its loot: { kind, target, at, and a fishing one's cont, x, y, facing }

local function CastSent(_, _, unit, target, _, spellID)
	if Safe.Value(unit) ~= "player" then return end
	local id = Safe.Value(spellID)
	local kind = id and CastKind(id)
	if not kind then return end
	cast = nil
	if kind == "open" then return end
	cast = { kind = kind, target = Safe.Value(target), at = GetTime() }
	if kind == "fish" then
		cast.cont, cast.x, cast.y = Here()
		cast.facing = Safe.Call(GetPlayerFacing)
	end
end

-- the open loot: the ID of the object of the world it's from (nil: from no such object), and the icon of the herb,
-- ore or fish in it (a vein's gems and stones come after its ore)
local TRADE_GOODS = 7
local function LootOf(kind)
	local object, icon, firstIcon
	for slot = 1, Safe.Call(GetNumLootItems) or 0 do
		local guid = Safe.Call(GetLootSourceInfo, slot)
		if type(guid) == "string" then
			object = object or tonumber(guid:match("^GameObject%-%d+%-%d+%-%d+%-%d+%-(%d+)%-"))
		end
		local link = Safe.Call(GetLootSlotLink, slot)
		if link then
			local ok, _, _, _, _, file, class, subclass = pcall(C_Item.GetItemInfoInstant, link)
			if ok and file then
				firstIcon = firstIcon or file
				if class == TRADE_GOODS and subclass == byKey[kind].subclass then icon = icon or file end
			end
		end
	end
	return object, icon or firstIcon
end

local function Looted()
	if not cast then return end
	local kind = cast.kind
	if GetTime() - cast.at > (kind == "fish" and FISH_WAIT or CAST_WAIT) then cast = nil return end
	local object, icon = LootOf(kind)
	if not object then return end                  -- (nothing to read yet: LOOT_OPENED comes after LOOT_READY)
	local done = cast
	cast = nil
	if kind ~= "fish" then
		local cont, x, y = Here()
		if cont then Record(kind, cont, x, y, object, done.target or byKey[kind].name, icon) end
		return
	end
	local name = PoolSince(done.at - POOL_SEEN)
	-- (a client that names the pool as the source needs no mouseover)
	if not name and object ~= BOBBER then name = byKey.fish.name end
	if not name or not done.cont then return end
	local x, y = done.x, done.y
	if Safe.Finite(done.facing) then               -- (0 is north, and it grows to the west: as x and y do)
		x, y = x + math.cos(done.facing) * CAST_REACH, y + math.sin(done.facing) * CAST_REACH
	end
	local _, new = Record(kind, done.cont, x, y, nil, name, icon)
	if new then ns:Print(L["Fishing pool added to the map: %s"], name) end
end

local owner
function mod:SetupGathering()
	if owner then return end
	owner = {}
	ns.RegisterEvent(owner, "UNIT_SPELLCAST_SENT", CastSent)
	ns.RegisterEvent(owner, "LOOT_READY", Looted)
	ns.RegisterEvent(owner, "LOOT_OPENED", Looted)
	-- (into another zone: with the map closed, at its next opening)
	local function Moved()
		if mod.db.gatheringHere and WorldMapFrame:IsShown() then mod:RefreshGathering() end
	end
	ns.RegisterEvent(owner, "ZONE_CHANGED_NEW_AREA", Moved)
	ns.RegisterEvent(owner, "ZONE_CHANGED", Moved)
	WorldMapFrame:HookScript("OnShow", Moved)
	if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum.TooltipDataType then
		TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Object, ObjectTooltip)
		GameTooltip:HookScript("OnTooltipCleared", TooltipCleared)
	end
end
