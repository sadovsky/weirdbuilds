-- Drives rom/editor.nes with the controller only: go to SECTOR and OFFSET, type WORD, quit.
local function press(button, times)
    for _ = 1, times or 1 do
        joypad.set(1, {[button] = true}); emu.frameadvance()
        joypad.set(1, {}); emu.frameadvance(); emu.frameadvance()
    end
end
local function shot(name)
    if os.getenv("SHOTS") then gui.savescreenshotas(os.getenv("SHOTS") .. "/" .. name .. ".png"); emu.frameadvance() end
end
emu.speedmode("maximum")
for _ = 1, 60 do emu.frameadvance() end
local sector, offset = tonumber(os.getenv("SECTOR")), tonumber(os.getenv("OFFSET"))
press("start", sector)
for _ = 1, 10 do emu.frameadvance() end
press("down", math.floor(offset / 32))
press("right", offset % 32)
shot("before")
local at = 0x6000 + sector * 512 + offset
for c in os.getenv("WORD"):gmatch(".") do
    local steps = c:byte() - memory.readbyte(at)
    press(steps > 0 and "A" or "B", math.abs(steps))
    press("right")
    at = at + 1
end
shot("after")
for _ = 1, 5 do emu.frameadvance() end
emu.exit()
