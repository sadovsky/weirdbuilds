-- Mesen 2 test script (NOT RUN in the build container: Mesen's --testrunner
-- aborted there, see README "Emulators"). The same checks run for real in
-- tests/test_refmatch.py and tests/test_render.py using cynes and py65.
--
--   Mesen --testrunner particle-life.nes tests/mesen/refmatch.lua
--
-- Runs 600 frames, checks that the main loop never overran into NMI, then
-- prints the particle RAM ($0300-$04FF) as hex for comparison with
--   python3 tools/refsim.py --ticks <ticks printed below> --dump
-- Exit code 0 = no lag frames.

local RAM = emu.memType.nesInternalRam
local NMI_COUNT, TICK_COUNT, LAG_COUNT = 0x00, 0x02, 0x06   -- zero page, see build/particle-life.lbl
local frames = 0

local function word(a)
  return emu.read(a, RAM) + emu.read(a + 1, RAM) * 256
end

emu.addEventCallback(function()
  frames = frames + 1
  if frames < 600 then return end
  local ticks, nmis, lag = word(TICK_COUNT), word(NMI_COUNT), emu.read(LAG_COUNT, RAM)
  print(string.format("frames=%d nmi_count=%d tick_count=%d lag_count=%d", frames, nmis, ticks, lag))
  -- the loop is mid-tick at an arbitrary point of the frame; for an exact
  -- dump park it first: write the wanted tick number to dbg_stop ($05F0/1)
  for base = 0x300, 0x4E0, 0x20 do
    local line = string.format("%04X: ", base)
    for i = 0, 31 do line = line .. string.format("%02x", emu.read(base + i, RAM)) end
    print(line)
  end
  emu.stop(lag == 0 and 0 or 1)
end, emu.eventType.endFrame)
