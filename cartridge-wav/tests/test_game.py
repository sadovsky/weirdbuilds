"""The Game Boy life of out/game.wav, driven headless in PyBoy."""
TITLE, PLAY, OVER = 1, 2, 3
BOOT_FRAMES = 120          # PyBoy's boot ROM takes ~64 frames, the game's init ~8


def mem16(pyboy, addr):
    return pyboy.memory[addr] | pyboy.memory[addr + 1] << 8


def text(pyboy, row, col, n):
    a = 0x9800 + row * 32 + col
    return bytes(pyboy.memory[a:a + n]).decode("ascii")


def forbid_rst(pyboy):
    """Trip if the CPU ever executes the RIFF header (RST $00-$28) or RST $38."""
    hits = []
    for vec in (0x00, 0x08, 0x10, 0x18, 0x20, 0x28, 0x38):
        pyboy.hook_register(0, vec, lambda v: hits.append(v), vec)
    return hits


def press_start(pyboy):
    pyboy.button("start")
    pyboy.tick(3, True, False)


def test_boots_to_title(pyboy, sym):
    pyboy.tick(300, True, False)
    assert pyboy.memory[sym["wState"]] == TITLE
    assert pyboy.memory[sym["wCrash"]] == 0
    assert text(pyboy, 3, 3, 13) == "CARTRIDGE.WAV"
    assert text(pyboy, 5, 0, 19) == "ONE FILE, TWO LIVES"
    assert text(pyboy, 16, 6, 7) == "HI 0000"
    assert pyboy.memory[0xFF40] == 0x93             # LCD on


def test_title_is_not_a_blank_screen(pyboy):
    pyboy.tick(300, True, False)
    colours = pyboy.screen.image.convert("L").getcolors()
    assert len(colours) >= 2
    dark = sum(n for n, c in colours if c < 128)
    assert 300 < dark < 160 * 144 // 2              # some text, mostly background


def test_press_start_blinks(pyboy):
    pyboy.tick(BOOT_FRAMES, True, False)
    seen = set()
    for _ in range(80):
        pyboy.tick(1, True, False)
        seen.add(text(pyboy, 12, 4, 11))
    assert seen == {"PRESS START", " " * 11}


def test_music_keeps_playing_and_loops(pyboy, sym):
    """All four channel order pointers advance and wrap back to the start (24 bars = 2688 frames)."""
    pyboy.tick(BOOT_FRAMES, True, False)
    seen = [set() for _ in range(4)]
    for _ in range(2688 + 120):
        pyboy.tick(1, False, False)
        for ch in range(4):
            seen[ch].add(mem16(pyboy, sym["wCh"] + ch * 7 + 3))
    for ch in range(4):
        order = sym[f"Order{ch + 1}"]
        assert seen[ch] == {order + 2 * i for i in range(1, 25)}     # every bar, nothing else
    assert pyboy.memory[sym["wCrash"]] == 0


def test_start_begins_game(pyboy, sym):
    pyboy.tick(BOOT_FRAMES, True, False)
    press_start(pyboy)
    assert pyboy.memory[sym["wState"]] == PLAY
    assert pyboy.memory[sym["wLives"]] == 3
    assert text(pyboy, 0, 0, 20) == "SCORE 0000   LIVES 3"


def test_player_moves_and_stops_at_walls(pyboy, sym):
    pyboy.tick(BOOT_FRAMES, True, False)
    press_start(pyboy)
    x0 = pyboy.memory[sym["wPlayerX"]]
    pyboy.button_press("left")
    pyboy.tick(5, True, False)
    assert pyboy.memory[sym["wPlayerX"]] < x0
    pyboy.tick(60, True, False)
    assert pyboy.memory[sym["wPlayerX"]] == 8       # left wall
    pyboy.button_release("left")
    pyboy.button_press("right")
    pyboy.tick(80, True, False)
    assert pyboy.memory[sym["wPlayerX"]] == 152     # right wall
    pyboy.button_release("right")


def test_idle_player_loses_then_returns_to_title(pyboy, sym):
    hits = forbid_rst(pyboy)
    pyboy.tick(BOOT_FRAMES, True, False)
    press_start(pyboy)
    pyboy.button_press("left")                      # park in the corner
    for _ in range(3000):
        pyboy.tick(1, True, False)
        if pyboy.memory[sym["wState"]] == OVER:
            break
    assert pyboy.memory[sym["wState"]] == OVER
    assert pyboy.memory[sym["wLives"]] == 0
    pyboy.button_release("left")
    pyboy.tick(3, True, False)
    assert text(pyboy, 8, 5, 9) == "GAME OVER"
    assert text(pyboy, 0, 13, 7) == "LIVES 0"
    press_start(pyboy)
    assert pyboy.memory[sym["wState"]] == TITLE
    assert text(pyboy, 3, 3, 13) == "CARTRIDGE.WAV"
    assert hits == []


def bot_step(pyboy, sym, held):
    """Steer the basket under the lowest falling note."""
    notes = [(pyboy.memory[sym["wNotes"] + 3 * i], pyboy.memory[sym["wNotes"] + 3 * i + 1])
             for i in range(3)]
    active = [n for n in notes if n[0]]
    want = None
    if active:
        target = max(active)[1] - 4                 # centre the 16 px basket on the 8 px note
        px = pyboy.memory[sym["wPlayerX"]]
        if px < target - 3:
            want = "right"
        elif px > target + 3:
            want = "left"
    if want != held:
        if held:
            pyboy.button_release(held)
        if want:
            pyboy.button_press(want)
    return want


def test_bot_can_play_and_score(pyboy, sym):
    """It is a real game: a simple bot catches notes, the score and speed go up,
    the HUD and the high score follow, and the CPU never strays into the RIFF header."""
    hits = forbid_rst(pyboy)
    pyboy.tick(BOOT_FRAMES, True, False)
    press_start(pyboy)
    held = None
    frames = 0
    while pyboy.memory[sym["wState"]] == PLAY and frames < 20000:
        held = bot_step(pyboy, sym, held)
        pyboy.tick(1, True, False)
        frames += 1
    score_bcd = mem16(pyboy, sym["wScore"])
    score = int(f"{score_bcd:04X}")
    assert pyboy.memory[sym["wState"]] == OVER, "bot should eventually lose as the speed ramps up"
    assert score >= 10, f"bot only scored {score}"
    assert pyboy.memory[sym["wSpeed"]] >= 2
    assert pyboy.memory[sym["wCrash"]] == 0
    pyboy.tick(3, True, False)
    assert text(pyboy, 0, 6, 4) == f"{score:04d}"
    assert mem16(pyboy, sym["wHiScore"]) == score_bcd
    if held:
        pyboy.button_release(held)
    press_start(pyboy)
    assert text(pyboy, 16, 6, 7) == f"HI {score:04d}"
    assert hits == []
    print(f"bot scored {score} in {frames} frames")
