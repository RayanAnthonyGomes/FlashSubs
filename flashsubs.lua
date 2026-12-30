-- FlashSubs: VLC interface script. Reports playback and draws subtitle lines.
local dir = vlc.config.userdatadir() .. "/flashsubs"
local lines, done, loaded_for, last_load = {}, {}, nil, 0

local function load(path)
  local f = vlc.io.open(dir .. "/subs.tsv", "r")
  if not f then return end
  local text = f:read("*a")
  f:close()
  lines, done, loaded_for = {}, {}, nil
  for row in text:gmatch("[^\r\n]+") do
    local kind, a, b, rest = row:match("^([DL])\t([%d%.]+)\t([%d%.]+)\t?(.*)$")
    if not loaded_for then loaded_for = row
    elseif kind == "D" then done[#done + 1] = { tonumber(a), tonumber(b) }
    elseif kind == "L" then lines[#lines + 1] = { tonumber(a), tonumber(b), rest }
    end
  end
  if loaded_for ~= path then lines, done = {}, {} end
end

local function tick()
  local item, input = vlc.input.item(), vlc.object.input()
  if not item or not input or not item:uri():match("^file:") then return end
  local path = vlc.strings.make_path(item:uri())
  local now = vlc.var.get(input, "time") / 1000000
  local f = vlc.io.open(dir .. "/state.txt", "w")
  if not f then return end
  f:write(path .. "\t" .. string.format("%.2f", now))
  f:close()
  if os.time() ~= last_load or loaded_for ~= path then
    last_load = os.time()
    load(path)
  end
  for _, l in ipairs(lines) do
    if now >= l[1] and now <= l[2] then
      vlc.osd.message(l[3], 1, "bottom", 400000)
      return
    end
  end
  for _, d in ipairs(done) do
    if now >= d[1] and now <= d[2] then return end
  end
  vlc.osd.message("FlashSubs: preparing subtitles...", 1, "top-right", 400000)
end

while true do
  pcall(tick)
  vlc.misc.mwait(vlc.misc.mdate() + 200000)
end
