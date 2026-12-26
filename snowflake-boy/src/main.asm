; Snowflake Boy -- snowflakes from one rule on a faked hexagonal grid.
; main.asm: header, set-up, buttons, main loop.
INCLUDE "defs.inc"
INCLUDE "tables.inc"
INCLUDE "isr.asm"
INCLUDE "grow.asm"
INCLUDE "draw.asm"

SECTION "Header", ROM0[$0100]
    nop
    jp Start
    ds $150 - @, 0      ; logo, title and checksums are written by rgbfix

; The test-suite patches these bytes in a copy of the ROM.
SECTION "Config", ROM0[$0150]
CfgAuto::   db 0        ; 1: skip the title screen
CfgMask::   dw 1        ; first starting crystal (see Orbits); 1 = a single cell
CfgDelay::  db 14       ; frames per generation (at least)
CfgStay::   db 0        ; 1: keep the finished snowflake

SECTION "Main", ROM0
Start:
    di
    ld sp, wStackTop
    ld b, a             ; $11 on a Game Boy Color
    ld hl, hVars
    ld c, hVarsEnd - hVars
    xor a
.clear
    ld [hli], a
    dec c
    jr nz, .clear
    ld a, b
    cp $11
    jr nz, .dmg
    ld a, 1
    ldh [hCGB], a
.dmg
    call ScreenOff
    xor a
    ldh [rNR52], a      ; sound off
    ldh [rIF], a
    ldh a, [hCGB]
    or a
    jr z, .nocolour
    ld a, 1             ; CGB: attribute map all zero
    ldh [rVBK], a
    ld hl, $9800
    ld bc, $0800
    call Clear
    xor a
    ldh [rVBK], a
.nocolour
    ld hl, $FE00        ; sprites: the two digits, everything else off
    ld bc, $00A0
    call Clear
    ld hl, $FE00
    ld a, 16 + 134
    ld [hli], a
    ld a, 8 + 2
    ld [hl], a
    ld hl, $FE04
    ld a, 16 + 134
    ld [hli], a
    ld a, 8 + 9
    ld [hl], a
    ld hl, IceTiles
    ld de, $9000
    ld bc, IceTilesEnd - IceTiles
    call Copy
    ld hl, TitleMap
    ld de, $9C00
    ld bc, $0400
    call Copy
    ld a, 32
    ldh [hMapRow], a
    ld a, VIEW_TITLE
    ldh [hView], a
    ld a, $08           ; STAT: interrupt at every horizontal blank
    ldh [rSTAT], a
    call ScreenOn
    ld a, [CfgMask]
    ldh [hMask], a
    ld a, [CfgMask + 1]
    ldh [hMask + 1], a
    ld a, [CfgAuto]
    or a
    jr nz, NewFlake
.title
    call WaitFrame
    ldh a, [hPress]
    and PAD_START | PAD_A
    jr z, .title

; ------------------------------------------------------------- main loop
NewFlake:
    xor a
    ldh [hPress], a
    ldh [hPaused], a
    ldh [hStep], a
    ldh [hDone], a
    dec a
    ldh [hDrawn], a     ; nothing drawn yet
    call FadeOut
    call ScreenOff
    call ClearWorld
    call PlaceCrystal
    call SetDigits
    call ScreenOn
    call DrawFront
    xor a
    ldh [hDrawn], a
NextGen:
    ld a, [CfgDelay]
    ld c, a
.delay
    push bc
    call WaitFrame
    call Buttons
    pop bc
    jr nz, NewFlake
    ldh a, [hStep]
    or a
    jr nz, .go
    ldh a, [hPaused]
    or a
    jr nz, .delay
    dec c
    jr nz, .delay
.go
    xor a
    ldh [hStep], a
    ldh a, [hGen]
    ld b, a
    ldh a, [hLast]
    cp b
    jr z, Finished
    ld a, b
    inc a
    ldh [hGen], a
    call Grow
    call ChooseView
    call SetDigits
    call DrawFront
    ldh a, [hGen]
    ldh [hDrawn], a
    jr NextGen

Finished:
    ld a, 1
    ldh [hDone], a
    ld bc, HOLD_FRAMES
.hold
    push bc
    call WaitFrame
    call Buttons
    pop bc
    jp nz, NewFlake
    ldh a, [hPaused]
    or a
    jr nz, .hold
    ld a, [CfgStay]
    or a
    jr nz, .hold
    dec bc
    ld a, b
    or c
    jr nz, .hold
    call RandomMask
    jp NewFlake

; Handle new presses.  NZ: start over with the crystal in hMask.  Uses BC, HL.
Buttons:
    ldh a, [hPress]
    ld b, a
    xor a
    ldh [hPress], a
    bit 0, b            ; A: pause
    jr z, .notA
    ldh a, [hPaused]
    xor 1
    ldh [hPaused], a
.notA
    bit 1, b            ; B: one generation
    jr z, .notB
    ld a, 1
    ldh [hPaused], a
    ldh [hStep], a
.notB
    bit 2, b            ; Select: the snowflake that starts from one cell
    jr z, .notSelect
    ld a, 1
    ldh [hMask], a
    xor a
    ldh [hMask + 1], a
    inc a
    ret
.notSelect
    bit 3, b            ; Start: a new one
    ret z
    call RandomMask
    or 1
    ret

; hMask = a random non-empty choice of the 9 groups, not the last one.
; The generator is a 16-bit LFSR; the moment it is asked stirs it.
RandomMask:
    ldh a, [hRng]
    ld l, a
    ldh a, [hRng + 1]
    ld h, a
    ldh a, [rDIV]
    xor l
    ld l, a
    ldh a, [hClock]
    add h
    ld h, a
.again
    ld a, h
    or l
    jr nz, .nonzero
    ld l, $E1
.nonzero
    ld c, 9
.shift
    srl h
    rr l
    jr nc, .nocarry
    ld a, h
    xor $B4
    ld h, a
.nocarry
    dec c
    jr nz, .shift
    ld a, h
    and 1
    ld b, a
    or l
    jr z, .again
    ldh a, [hMask]
    cp l
    jr nz, .new
    ldh a, [hMask + 1]
    cp b
    jr z, .again
.new
    ld a, l
    ldh [hMask], a
    ldh [hRng], a
    ld a, b
    ldh [hMask + 1], a
    ld a, h
    ldh [hRng + 1], a
    ret

; Sleep until the next VBlank has been handled, then read the buttons.
WaitFrame::
    halt
    nop
    ldh a, [hFrame]
    or a
    jr z, WaitFrame
    xor a
    ldh [hFrame], a
    ld a, $10
    ldh [rP1], a
    ldh a, [rP1]
    ldh a, [rP1]
    ldh a, [rP1]
    cpl
    and $0F
    ld b, a
    ld a, $30
    ldh [rP1], a
    ldh a, [hPad]
    xor b
    and b
    ld c, a
    ld a, b
    ldh [hPad], a
    ldh a, [hPress]
    or c
    ldh [hPress], a
    ret

; ---------------------------------------------------------------- set-up
; Empty cells, bitmap and maps.  The screen must be off.
ClearWorld:
    ld hl, wCells
    ld bc, 65 * 64
    call Clear
    ld hl, $8000
    ld bc, $1000
    call Clear
    ld hl, $9800
    ld bc, $0800
    call Clear
    ld hl, Glyphs       ; digits go where the snowflake can't
    ld bc, DigitTiles
.digit
    ld a, [bc]
    inc bc
    ld e, a             ; $8000 + tile * 16
    swap e
    ld d, e
    ld a, e
    and $F0
    ld e, a
    ld a, d
    and $0F
    or $80
    ld d, a
REPT 16
    ld a, [hli]
    ld [de], a
    inc e
ENDR
    ld a, l
    cp LOW(GlyphsEnd)
    jr nz, .digit
    ld a, 32
    ldh [hMapRow], a
    xor a
    ldh [hGen], a
    ldh [hView], a
    ldh [hFade], a
    ret

; Freeze the groups chosen in hMask and list their cells as the first front.
PlaceCrystal:
    call SetFresh
    ld a, HIGH(wFront0)
    ldh [hCur], a
    ld d, a
    ld e, 0
    ldh a, [hMask]
    ld c, a
    ldh a, [hMask + 1]
    ld b, a
    ld hl, Orbits
    ld a, ORBITS
.group
    push af
    srl b
    rr c
    push bc
    ld a, [hli]
    ld b, [hl]          ; b = cells, a = radius
    inc hl
    jr c, .freeze
    ld c, b             ; not chosen: skip the addresses
    ld b, 0
    add hl, bc
    add hl, bc
    jr .next
.freeze
    ldh [hRadius], a    ; groups are sorted by radius
.cell
    ld a, [hli]
    ld [de], a
    inc de
    ld c, a
    ld a, [hli]
    ld [de], a
    inc de
    push hl
    ld h, a
    ld l, c
    ldh a, [hFresh]
    ld [hl], a
    pop hl
    dec b
    jr nz, .cell
.next
    pop bc
    pop af
    dec a
    jr nz, .group
    ld a, e             ; at most 61 cells, so under a page
    rrca
    ldh [hCount], a
    ldh a, [hRadius]    ; stop where the next generation might leave the world
    ld b, a
    ld a, MAX_RADIUS
    sub b
    ldh [hLast], a
    ret

FadeOut:
    ldh a, [hView]
    cp VIEW_TITLE
    jr nz, .fade
    ld a, [CfgAuto]
    or a
    ret nz
.fade
    ldh a, [hFade]
    inc a
    ldh [hFade], a
    ld a, 1
    ldh [hFadeDirty], a
    ld c, 6
.wait
    push bc
    call WaitFrame
    pop bc
    dec c
    jr nz, .wait
    ldh a, [hFade]
    cp 3
    jr nz, .fade
    ret

; Turn the screen off, in VBlank as the hardware demands.
ScreenOff:
    di
.wait
    ldh a, [rLY]
    cp 144
    jr c, .wait
    xor a
    ldh [rLCDC], a
    ret

; Turn it on in view hView with the palettes for hFade.
ScreenOn:
    call SetPalettes
    xor a
    ldh [hJobs], a
    ldh [rIF], a
    ld a, 3             ; VBlank and STAT
    ldh [rIE], a
    ld a, $80           ; one blank frame; the handler picks the view
    ldh [rLCDC], a
    ei
    ret

Clear:                  ; HL, BC bytes
    xor a
    ld [hli], a
    dec bc
    ld a, b
    or c
    jr nz, Clear
    ret

Copy:                   ; HL -> DE, BC bytes
    ld a, [hli]
    ld [de], a
    inc de
    dec bc
    ld a, b
    or c
    jr nz, Copy
    ret
