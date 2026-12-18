; ---------------------------------------------------------------------- UI
; Video setup, title screen, joypad, cursor, stats rows, inspector.
SECTION "UI", ROM0

; LCD is off.  Load tiles, maps, palettes and the static sprites.
InitVideo::
    ld hl, $8000
    ld bc, $2000
    call ClearMem
    ld hl, Font
    ld de, $8000
    ld bc, FontEnd - Font
    call CopyMem
    ld hl, SpriteTiles
    ld de, $8600
    ld bc, SpriteTilesEnd - SpriteTiles
    call CopyMem
    ; BG map: 16x16 soup tiles.  Tile T is at $8800 + 16 T = index T ^ $80.
    ld hl, $9800
    ld a, $80
    ld c, 16
.maprow
    ld b, 16
.mapcol
    ld [hli], a
    inc a
    dec b
    jr nz, .mapcol
    ld de, 16
    add hl, de
    dec c
    jr nz, .maprow
    ; OAM: everything off screen
    ld hl, $FE00
    ld b, 160
    xor a
.oam
    ld [hli], a
    dec b
    jr nz, .oam
    ld a, $B4           ; DMG shades: free white, ancestor light,
    ldh [rBGP], a       ; parasite black, other dark
    ld a, $FC
    ldh [rOBP0], a
    ld a, $08
    ldh [rOBP1], a
    xor a
    ldh [rSCX], a
    ldh [rSCY], a
    ldh [rWY], a
    ld a, 7
    ldh [rWX], a
    ldh a, [hIsCGB]
    or a
    jr nz, .cgb
    ; DMG: all 256 BG tiles are soup, so the strip right of the soup is
    ; covered by 32 solid 8x16 sprites (OAM entries 8..39).
    ld hl, $FE00 + 4 * 8
    ld c, 16            ; y
.striprow
    ld b, 136           ; x
.stripcol
    ld a, c
    ld [hli], a
    ld a, b
    ld [hli], a
    ld a, $60
    ld [hli], a
    ld a, $10           ; OBP1
    ld [hli], a
    ld a, b
    add 8
    ld b, a
    cp 168
    jr nz, .stripcol
    ld a, c
    add 16
    ld c, a
    cp 144
    jr nz, .striprow
    ret
.cgb
    xor a
    ld hl, CGBPalettes
    ld b, CGBPalettesEnd - CGBPalettes
    call LoadBGPal
    xor a
    ld hl, CGBObjPalette
    ld b, CGBObjPaletteEnd - CGBObjPalette
    call LoadOBJPal
    ld a, 1
    ldh [rVBK], a
    ; the font again in VRAM bank 1 at $9000, for the strip next to the soup
    ld hl, Font
    ld de, $9000
    ld bc, FontEnd - Font
    call CopyMem
    ; attributes: soup palette 0; stats rows and the window palette 1
    ld hl, $9A00
    ld bc, $0600
.attr
    ld a, 1
    ld [hli], a
    dec bc
    ld a, b
    or c
    jr nz, .attr
    ; strip: bank-1 tiles, palette 1
    ld hl, $9800 + 16
    ld c, 16
.sattr
    ld b, 4
    ld a, $09
.sattr2
    ld [hli], a
    dec b
    jr nz, .sattr2
    ld de, 28
    add hl, de
    dec c
    jr nz, .sattr
    ; legend colours (palettes 2..4)
    ld a, $0A
    ld hl, $9800 + 32 * 6 + 16
    call .four
    ld a, $0B
    ld hl, $9800 + 32 * 8 + 16
    call .four
    ld a, $0C
    ld hl, $9800 + 32 * 10 + 16
    call .four
    xor a
    ldh [rVBK], a
    ; strip tiles: blank, with a legend
    ld hl, $9800 + 16
    ld c, 16
.stile
    xor a
    ld [hli], a
    ld [hli], a
    ld [hli], a
    ld [hli], a
    ld de, 28
    add hl, de
    dec c
    jr nz, .stile
    ld hl, StrLegend
.legend
    ld a, [hli]
    or a
    ret z
    ld e, a
    ld a, [hli]
    ld d, a
    ld b, 4
.lchar
    ld a, [hli]
    sub 32
    ld [de], a
    inc de
    dec b
    jr nz, .lchar
    jr .legend
.four
    ld [hli], a
    ld [hli], a
    ld [hli], a
    ld [hli], a
    ret

StrLegend:
    dw $9800 + 32 * 1 + 16
    db "TIER"
    dw $9800 + 32 * 2 + 16
    db "RA  "
    dw $9800 + 32 * 3 + 16
    db "BOY "
    dw $9800 + 32 * 6 + 16
    db "ANC "
    dw $9800 + 32 * 8 + 16
    db "PAR "
    dw $9800 + 32 * 10 + 16
    db "OTH "
    dw $9800 + 32 * 12 + 16
    db "FREE"
    db 0

; HL = source, DE = destination, BC = count
CopyMem::
    ld a, [hli]
    ld [de], a
    inc de
    dec bc
    ld a, b
    or c
    jr nz, CopyMem
    ret

; Write B to [HL++] when VRAM is writable (LCD on).
PutVRAM:
    di
.wait
    ldh a, [rSTAT]
    and 2
    jr nz, .wait
    ld [hl], b
    ei
    inc hl
    ret

; Print the zero-terminated ASCII string DE at HL (VRAM).
PrintVRAM:
    ld a, [de]
    or a
    ret z
    sub 32
    ld b, a
    call PutVRAM
    inc de
    jr PrintVRAM

; Blank the window map (20 x 18 visible cells).
ClearWindow:
    ld hl, $9C00
    ld c, 18
.row
    ld a, 20
.col
    push af
    ld b, 0
    call PutVRAM
    pop af
    dec a
    jr nz, .col
    ld de, 12
    add hl, de
    dec c
    jr nz, .row
    ret

WaitFrame:
    xor a
    ldh [hFrameFlag], a
.wait
    ldh a, [hFrameFlag]
    or a
    jr z, .wait
    ret

; Title.  Out: carry clear and HL = seed (DIV and the frame counter at the
; moment Start is pressed), or carry set when a saved soup was loaded.
TitleScreen:
    call ClearWindow
    ld hl, $9C00 + 32 * 3 + 5
    ld de, StrTitle1
    call PrintVRAM
    ld hl, $9C00 + 32 * 5 + 1
    ld de, StrTitle2
    call PrintVRAM
    ld hl, $9C00 + 32 * 10 + 2
    ld de, StrTitle3
    call PrintVRAM
    call HaveSave
    jr nz, .loop
    ld hl, $9C00 + 32 * 12 + 2
    ld de, StrTitle4
    call PrintVRAM
.loop
    call WaitFrame
    call ReadJoypad
    ldh a, [hJoyNew]
    bit 3, a            ; Start
    jr nz, .start
    bit 0, a            ; A
    jr z, .loop
    call HaveSave
    jr nz, .loop
    call LoadState
    scf
    ret
.start
    ldh a, [rDIV]
    ld h, a
    ldh a, [hFrame]
    ld l, a
    or a
    ret

StrTitle1: db "TIERRA BOY", 0
StrTitle2: db "A SOUP OF PROGRAMS", 0
StrTitle3: db "START: NEW SOUP", 0
StrTitle4: db "A: CONTINUE SAVE", 0

EnterSoupView::
    xor a
    ldh [hMode], a
    ld a, LCDC_SOUP_TOP
    ldh [hLcdcTop], a
    ld a, LCDC_SOUP_BOT
    ldh [hLcdcBot], a
    ret

ReadJoypad:
    ld a, $20           ; d-pad
    ldh [rP1], a
    ldh a, [rP1]
    ldh a, [rP1]
    cpl
    and $0F
    swap a
    ld b, a
    ld a, $10           ; buttons
    ldh [rP1], a
    ldh a, [rP1]
    ldh a, [rP1]
    ldh a, [rP1]
    ldh a, [rP1]
    cpl
    and $0F
    or b
    ld b, a
    ld a, $30
    ldh [rP1], a
    ldh a, [hJoy]
    ld c, a
    xor b
    ld d, a             ; changed
    and b
    ldh [hJoyNew], a
    ld a, d
    and c
    ldh [hJoyRel], a
    ld a, b
    ldh [hJoy], a
    ret

HandleInput:
    ldh a, [hMode]
    or a
    jp nz, InspectorInput
    ; ---- d-pad: move the cursor (repeat while held)
    ldh a, [hJoyNew]
    ld b, a
    ldh a, [hFrame]
    and 3
    jr nz, .norepeat
    ldh a, [hJoy]
    or b
    ld b, a
.norepeat
    ld hl, wCurX
    bit 4, b
    jr z, .nr
    inc [hl]
.nr
    bit 5, b
    jr z, .nl
    dec [hl]
.nl
    ld a, [hl]
    and 63
    ld [hli], a
    bit 7, b
    jr z, .nd
    inc [hl]
.nd
    bit 6, b
    jr z, .nu
    dec [hl]
.nu
    ld a, [hl]
    and 63
    ld [hl], a
    ; ---- Start / Select: act on release so the combination can be told apart
    ldh a, [hJoy]
    and PAD_START | PAD_SELECT
    cp PAD_START | PAD_SELECT
    jr nz, .nocombo
    ld a, [wCombo]
    or a
    jr nz, .buttons
    inc a
    ld [wCombo], a
    ld a, [wTurbo]      ; Start+Select: turbo
    xor 1
    ld [wTurbo], a
    call StatsRow1
    jr .buttons
.nocombo
    ldh a, [hJoyRel]
    ld b, a
    ld a, [wCombo]
    or a
    jr nz, .endcombo
    bit 3, b
    jr z, .nostart
    push bc
    call Inject         ; Start: a fresh ancestor
    pop bc
.nostart
    bit 2, b
    jr z, .buttons
    ld a, [wMutOn]      ; Select: next mutation rate
    inc a
    and 3
    call SetRate
    call StatsRow1
    jr .buttons
.endcombo
    ldh a, [hJoy]
    and PAD_START | PAD_SELECT
    jr nz, .buttons
    ld [wCombo], a
.buttons
    ldh a, [hJoyNew]
    bit 1, a
    jr z, .nob
    ldh a, [hPaused]    ; B: single step while paused
    or a
    jr z, .nob
    ld hl, wStepReq
    inc [hl]
.nob
    ldh a, [hJoyNew]
    bit 0, a
    ret z
    ldh a, [hPaused]
    or a
    jr nz, .apaused
    inc a               ; A while running: pause and save
    ldh [hPaused], a
    call SaveState
    jp StatsRow1
.apaused
    call FindCreatureAtCursor
    jr nc, .resume
    ld [wInsSlot], a    ; A on a creature while paused: inspect it
    xor a
    ld [wInsTop], a
    jp OpenInspector
.resume
    xor a
    ldh [hPaused], a
    jp StatsRow1

; Which creature owns the cell under the cursor?  Carry set and A = slot.
FindCreatureAtCursor:
    ld a, [wCurY]       ; cell = y * 64 + x
    ld d, a
    ld e, 0
    srl d
    rr e
    srl d
    rr e
    ld a, [wCurX]
    or e
    ld e, a
    ld hl, wTable
    ld c, 0
.loop
    ld a, [hl]
    or a
    jr z, .next
    push hl
    inc l
    inc l
    ld a, e
    sub [hl]
    ld b, a
    inc l
    ld a, d
    sbc [hl]
    jr nz, .miss
    inc l
    ld a, b
    cp [hl]
    jr nc, .miss
    pop hl
    ld a, c
    scf
    ret
.miss
    pop hl
.next
    ld a, l
    add REC
    ld l, a
    jr nc, .nc
    inc h
.nc
    inc c
    ld a, c
    cp MAXC
    jr nz, .loop
    or a
    ret

; Cursor sprite plus IP markers for the creatures next in line for the CPU.
UpdateSprites:
    ld hl, wOAM
    ld a, [wCurY]
    add a
    add 15
    ld [hli], a
    ld a, [wCurX]
    add a
    add 7
    ld [hli], a
    ld a, $62
    ld [hli], a
    xor a
    ld [hli], a
    ld b, N_MARKERS
    ld a, [wNpop]
    or a
    jr z, .hide
    ld a, [wCur]
    ld c, a
    ld d, MAXC          ; slots left to look at
.slot
    push hl
    ld a, c
    call RecHL
    ld a, [hl]
    or a
    jr z, .skip
    ld a, l
    add C_IP
    ld l, a
    ld a, [hli]
    ld e, a
    ld a, [hl]
    pop hl
    push de
    ld d, a             ; DE = ip
    ld a, e
    rlca
    rlca
    and 3
    ld e, a
    ld a, d
    add a
    add a
    or e                ; row = ip >> 6
    add a
    add 16
    ld [hli], a
    pop de
    ld a, e
    and 63
    add a
    add 8
    ld [hli], a
    ld a, $64
    ld [hli], a
    xor a
    ld [hli], a
    dec b
    ret z
    push hl
.skip
    pop hl
    inc c
    ld a, c
    cp MAXC
    jr c, .inrange
    ld c, 0
.inrange
    dec d
    jr nz, .slot
.hide
    xor a
.hideloop
    ld [hli], a
    ld [hli], a
    ld [hli], a
    ld [hli], a
    dec b
    jr nz, .hideloop
    ret

; ------------------------------------------------------------ stats rows
; Once a second: census by size class, instructions/s, oldest lineage.
UpdateStats::
    ld hl, wTotal
    ld a, [hli]
    ld e, a
    ld d, [hl]
    ld hl, wPrevTotal
    ld a, e
    sub [hl]
    ld [wIPS], a
    ld a, e
    ld [hli], a
    ld a, d
    sbc [hl]
    ld [wIPS + 1], a
    ld [hl], d
    xor a
    ld hl, wCensus
    ld [hli], a
    ld [hli], a
    ld [hli], a
    ld [hli], a
    ld [hl], a          ; wMaxGen
    ld hl, wTable
    ld b, MAXC
.census
    ld a, [hl]
    or a
    jr z, .next
    push hl
    ld a, l
    add C_LEN
    ld l, a
    ld a, [hl]
    call SizeClassBits
    ld a, l
    add C_GEN - C_LEN
    ld l, a
    ld a, [wMaxGen]
    cp [hl]
    jr nc, .gen
    ld a, [hl]
    ld [wMaxGen], a
.gen
    ld a, c
    swap a
    rrca
    and 3
    add LOW(wCensus)
    ld l, a
    ld h, HIGH(wCensus)
    inc [hl]
    pop hl
.next
    ld a, l
    add REC
    ld l, a
    jr nc, .nc
    inc h
.nc
    dec b
    jr nz, .census
    ; row 0: "ANC nn PAR nn OTH nn"
    ld hl, StrRow0
    ld de, wText
    call CopyText
    ld a, [wCensus + 1]
    ld de, wText + 4
    call PutDec2
    ld a, [wCensus + 2]
    ld de, wText + 11
    call PutDec2
    ld a, [wCensus + 3]
    ld de, wText + 18
    call PutDec2
    ld a, [wTextDirty]
    or 1
    ld [wTextDirty], a
    ; fall through

; row 1: "IPS:nnnnn RAY  G:nnn"
StatsRow1::
    ld hl, StrRow1
    ld de, wText + 20
    call CopyText
    ldh a, [hPaused]
    or a
    jr z, .running
    ld hl, StrPaused
    ld de, wText + 20
    call CopyText
    jr .rate
.running
    ld a, [wIPS]
    ld l, a
    ld a, [wIPS + 1]
    ld h, a
    ld de, wText + 24
    call PutDec5
    ld a, [wTurbo]
    or a
    jr z, .rate
    ld a, "T" - 32
    ld [wText + 29], a
.rate
    ld a, [wMutOn]
    add a
    add a
    add LOW(StrRates)
    ld l, a
    ld a, HIGH(StrRates)
    adc 0
    ld h, a
    ld de, wText + 30
    ld b, 4
.ratechar
    ld a, [hli]
    sub 32
    ld [de], a
    inc de
    dec b
    jr nz, .ratechar
    ld a, [wMaxGen]
    ld l, a
    ld h, 0
    ld de, wLine
    call PutDec5
    ld hl, wLine + 2
    ld de, wText + 37
    ld b, 3
.genchar
    ld a, [hli]
    ld [de], a
    inc de
    dec b
    jr nz, .genchar
    ld a, [wTextDirty]
    or 2
    ld [wTextDirty], a
    ret

StrRow0:   db "ANC 00 PAR 00 OTH 00", 0
StrRow1:   db "IPS:00000      G:000", 0
StrPaused: db "PAUSED    ", 0
StrRates:  db "OFF LOW RAY HIGH"

; Copy the ASCII string HL to DE as tile indices.
CopyText:
    ld a, [hli]
    or a
    ret z
    sub 32
    ld [de], a
    inc de
    jr CopyText

; A (0..99) as two decimal digits at DE
PutDec2:
    ld b, "0" - 32 - 1
.tens
    inc b
    sub 10
    jr nc, .tens
    add 10 + "0" - 32
    ld c, a
    ld a, b
    ld [de], a
    inc de
    ld a, c
    ld [de], a
    ret

; HL as five decimal digits at DE
PutDec5:
    ld bc, -10000
    call .digit
    ld bc, -1000
    call .digit
    ld bc, -100
    call .digit
    ld bc, -10
    call .digit
    ld a, l
    add "0" - 32
    ld [de], a
    ret
.digit
    ld a, "0" - 32 - 1
.sub
    inc a
    add hl, bc
    jr c, .sub
    push af
    ld a, l             ; undo the last subtraction
    sub c
    ld l, a
    ld a, h
    sbc b
    ld h, a
    pop af
    ld [de], a
    inc de
    ret

; ------------------------------------------------------------- inspector
; Full-screen window: registers and a disassembly of one creature.
OpenInspector:
    ld a, 1
    ldh [hMode], a
    ld a, LCDC_TEXT
    ldh [hLcdcTop], a
    ldh [hLcdcBot], a
    ; fall through

DrawInspector:
    ld a, [wInsSlot]
    call RecHL
    push hl
    ; line 0: "SLOT xx LEN xx G xx"
    ld hl, StrIns0
    ld de, wLine
    call CopyText
    ld a, [wInsSlot]
    ld de, wLine + 5
    call PutHex
    pop hl
    push hl
    ld a, l
    add C_LEN
    ld l, a
    ld a, [hl]
    ld de, wLine + 12
    call PutHex
    ld a, l
    add C_GEN - C_LEN
    ld l, a
    ld a, [hl]
    ld de, wLine + 17
    call PutHex
    ld b, 0
    call BlitLine
    ; line 1: "IP xxxx ERR xx"
    ld hl, StrIns1
    ld de, wLine
    call CopyText
    pop hl
    push hl
    ld a, l
    add C_IP + 1
    ld l, a
    ld de, wLine + 3
    call PutHex16
    pop hl
    push hl
    ld a, l
    add C_ERR
    ld l, a
    ld a, [hl]
    ld de, wLine + 12
    call PutHex
    ld b, 1
    call BlitLine
    ; line 2: "AX xxxx BX xxxx"
    ld hl, StrIns2
    ld de, wLine
    call CopyText
    pop hl
    push hl
    ld a, l
    add C_AX + 1
    ld l, a
    ld de, wLine + 3
    call PutHex16
    inc l
    inc l
    inc l
    ld de, wLine + 11
    call PutHex16
    ld b, 2
    call BlitLine
    ; line 3: "CX xxxx DX xxxx"
    ld hl, StrIns3
    ld de, wLine
    call CopyText
    pop hl
    push hl
    ld a, l
    add C_CX + 1
    ld l, a
    ld de, wLine + 3
    call PutHex16
    inc l
    inc l
    inc l
    ld de, wLine + 11
    call PutHex16
    ld b, 3
    call BlitLine
    ld hl, StrBlank
    ld de, wLine
    call CopyText
    ld b, 4
    call BlitLine
    ; lines 5..17: disassembly from start + wInsTop
    pop hl
    inc l
    inc l
    ld a, [hli]
    ld e, a
    ld a, [hli]
    ld d, a             ; DE = start
    ld a, [hl]
    ldh [hTmp], a       ; length
    ld a, l
    add C_IP - C_LEN
    ld l, a
    ld a, [hli]
    ld [wHashLo], a     ; (scratch) ip
    ld a, [hl]
    ld [wHashHi], a
    ld a, [wInsTop]
    ld c, a             ; offset
    add e
    ld e, a
    jr nc, .nc
    inc d
.nc
    ld b, 5
.line
    push bc
    push de
    ld hl, StrBlank
    ld de, wLine
    call CopyText
    pop de
    pop bc
    ldh a, [hTmp]
    ld h, a
    ld a, c
    cp h
    jr nc, .blit        ; past the end of the creature: blank line
    push bc
    push de
    ld h, d
    ld l, e
    ld a, h
    ld de, wLine
    call PutHex
    ld a, l
    ld de, wLine + 2
    call PutHex
    ; '>' marks the instruction pointer
    ld a, [wHashLo]
    cp l
    jr nz, .noip
    ld a, [wHashHi]
    cp h
    jr nz, .noip
    ld a, ">" - 32
    ld [wLine + 4], a
.noip
    ld a, h
    or HIGH(wSoup)
    ld h, a
    ld a, [hl]
    ld b, a
    bit 7, b            ; '*' marks a cell written by a mutation
    jr z, .nomut
    ld a, "*" - 32
    ld [wLine + 13], a
.nomut
    ld a, b
    and $1F
    ld l, a
    ld h, 0
    add hl, hl
    add hl, hl
    add hl, hl
    ld de, Mnemonics
    add hl, de
    ld de, wLine + 5
    ld b, 8
.mn
    ld a, [hli]
    sub 32
    ld [de], a
    inc de
    dec b
    jr nz, .mn
    pop de
    pop bc
.blit
    push bc
    push de
    call BlitLine
    pop de
    pop bc
    inc de
    inc c
    inc b
    ld a, b
    cp 18
    jr nz, .line
    ret

StrIns0:  db "SLOT 00 LEN 00 G 00 ", 0
StrIns1:  db "IP 0000 ERR 00      ", 0
StrIns2:  db "AX 0000 BX 0000     ", 0
StrIns3:  db "CX 0000 DX 0000     ", 0
StrBlank: db "                    ", 0

Mnemonics:
    db "NOP0    NOP1    NOT0    SHL     ZERO    IFZ     SUB_AB  SUB_AC  "
    db "INC_A   INC_B   DEC_C   INC_C   PUSH_AX PUSH_BX PUSH_CX PUSH_DX "
    db "POP_AX  POP_BX  POP_CX  POP_DX  JMP     JMPB    CALL    RET     "
    db "MOV_CD  MOV_AB  MOV_IAB ADR     ADRB    ADRF    MAL     DIVIDE  "

; A as two hex digits at DE (advances DE).  Preserves HL.
PutHex:
    push af
    swap a
    call .nibble
    pop af
.nibble
    and $0F
    cp 10
    jr c, .digit
    add "A" - "0" - 10
.digit
    add "0" - 32
    ld [de], a
    inc de
    ret

; The 16-bit value whose high byte is at HL (low byte at HL-1), as hex at DE.
; Leaves HL on the low byte.
PutHex16:
    ld a, [hld]
    call PutHex
    ld a, [hl]
    jp PutHex

; Copy wLine to window row B.
BlitLine:
    ld l, b
    ld h, 0
    add hl, hl
    add hl, hl
    add hl, hl
    add hl, hl
    add hl, hl
    ld de, $9C00
    add hl, de
    ld de, wLine
    ld c, 20
.loop
    ld a, [de]
    ld b, a
    call PutVRAM
    inc de
    dec c
    jr nz, .loop
    ret

InspectorInput:
    ldh a, [hJoyNew]
    ld b, a
    bit 1, b            ; B: back to the paused soup
    jr nz, .close
    bit 0, b            ; A: back and resume
    jr nz, .resume
    ld a, [wInsTop]
    bit 7, b
    jr z, .notdown
    add 4
    cp 252
    jr c, .scroll
    ret
.notdown
    bit 6, b
    ret z
    sub 4
    ret c
.scroll
    ld [wInsTop], a
    jp DrawInspector
.resume
    xor a
    ldh [hPaused], a
.close
    call EnterSoupView
    jp StatsRow1

SECTION "Font", ROM0
Font:
INCLUDE "font.inc"
FontEnd:
SpriteTiles:            ; tiles $60.. (8x16 sprites use pairs)
    ds 16, $FF, $00                 ; $60 solid, colour 1
    ds 16, $FF, $00                 ; $61
    db $F0,$F0, $90,$90, $90,$90, $F0,$F0, 0,0, 0,0, 0,0, 0,0   ; $62 cursor box
    ds 16, 0                        ; $63
    db $C0,$C0, $C0,$C0, 0,0, 0,0, 0,0, 0,0, 0,0, 0,0           ; $64 IP dot
    ds 16, 0                        ; $65
SpriteTilesEnd:
