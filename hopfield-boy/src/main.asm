; Hopfield Boy -- a 144 neuron memory you can scribble on.
; main.asm: header, set-up, buttons, drawing and remembering.
INCLUDE "defs.inc"
INCLUDE "tables.inc"
INCLUDE "net.asm"
INCLUDE "draw.asm"

SECTION "Header", ROM0[$0100]
    nop
    jp Start
    ds $150 - @, 0      ; logo, title and checksums are written by rgbfix

; The test-suite patches these bytes in a copy of the ROM.
SECTION "Config", ROM0[$0150]
CfgAuto::   db 0        ; 1: skip the title, show CfgBits and remember it
CfgSpeed::  db 4        ; frames per flip (at least)
CfgBits::   ds 18, 0    ; a drawing, one bit per cell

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
    ldh a, [rLY]        ; the screen may only be turned off in VBlank
    cp 144
    jr c, .dmg
    xor a
    ldh [rLCDC], a
    ldh [rNR52], a      ; sound off
    ldh [rSCX], a
    ldh [rSCY], a
    ldh [rSTAT], a
    ld hl, $8000
    ld bc, $2000
    call Clear
    ld hl, $FE00
    ld bc, $00A0
    call Clear
    ld hl, Tiles
    ld de, $8000
    ld bc, TilesEnd - Tiles
    call Copy
    ld hl, PlayMap
    ld de, $9800
    ld bc, 18 * 32
    call Copy
    ld hl, TitleMap
    ld de, $9C00
    ld bc, 18 * 32
    call Copy
    ldh a, [hCGB]
    or a
    jr z, .grey
    ld a, 1             ; attribute maps
    ldh [rVBK], a
    ld hl, $9800
    ld bc, $0800
    call Clear
    ld hl, PlayPalettes
    ld de, $9800
    ld bc, 18 * 32
    call Copy
    xor a
    ldh [rVBK], a
.grey
    ld a, T_CURSOR
    ld [$FE02], a
    ld a, T_CORNER
    ld [$FE06], a
    ld [$FE0A], a
    ld [$FE0E], a
    ld [$FE12], a
    ld a, $20           ; corners are one tile, mirrored
    ld [$FE0B], a
    ld a, $40
    ld [$FE0F], a
    ld a, $60
    ld [$FE13], a
    call SetPalettes

    call ResetNet
    ld a, $FF
    ldh [hFound], a
    ldh [hLast], a
    ldh [hColumnAt], a
    ld a, 5
    ldh [hX], a
    ldh [hY], a
    ld a, [CfgSpeed]
    ldh [hSpeed], a
    ld hl, TextDraw
    call Status
    call Digits
    xor a
    ldh [rIF], a
    inc a
    ldh [rIE], a        ; VBlank only
    ld a, LCDC_TITLE
    ldh [hLCDC], a
    ldh [rLCDC], a
    ei
    call WaitFrame
    ld a, [CfgAuto]
    or a
    jr nz, Auto
.title
    call WaitFrame
    ldh a, [hPress]
    and 1 << PAD_START
    jr z, .title
    call ShowBoard
    call PlotNow
    jr Drawing

Auto:
    call ShowBoard
    ld hl, CfgBits
    ld de, wBits
    ld bc, 18
    call Copy
    call LoadBits
    call PlotNow
    call WaitFrame
    jp Remember

ShowBoard:
    ld a, LCDC_PLAY
    ldh [hLCDC], a
    ld a, 1
    ldh [hShow], a
    xor a
    ldh [hPress], a
    ret

; --------------------------------------------------------------- drawing
Drawing:
    call WaitFrame
    ld hl, hPress
    bit PAD_SELECT, [hl]
    jr z, .notSelect
    ldh a, [hOn]        ; Select: clear, or smudge if there is nothing to clear
    or a
    push af
    call z, Smudge
    pop af
    call nz, Wipe
    xor a
    ldh [hPress], a
    jr Drawing
.notSelect
    bit PAD_START, [hl]
    jr z, .notStart
    ld [hl], 0
    ldh a, [hOn]
    or a
    jr z, Drawing       ; nothing to remember
    jp Remember
.notStart
    ldh a, [hPad]       ; A draws and B erases for as long as they are held
    ld b, 1
    bit PAD_A, a
    jr nz, .paint
    dec b
    bit PAD_B, a
    jr z, .move
.paint
    call UnderCursor
    ld a, [hl]
    cp b
    jr z, .move
    push hl
    call BeginEdit
    pop hl
    ld a, l
    call Flip
    call PlotNow
.move                   ; after painting, so that no cell on the way is missed
    ldh a, [hPress]
    ld b, a
    xor a
    ldh [hPress], a
    call Move
    jr Drawing

; HL = the cell under the cursor.
UnderCursor:
    ldh a, [hY]
    add a
    add a
    ld l, a
    add a
    add l
    ld l, a
    ldh a, [hX]
    add l
    ld l, a
    ld h, HIGH(wX)
    ret

; The drawing is about to change: forget the last result.
BeginEdit:
    ld a, 1
    ldh [hShow], a
    ldh a, [hMode]
    or a
    ret z
    xor a
    ldh [hMode], a
    ldh [hSteps], a
    dec a
    ldh [hFound], a
    call Digits
    ld hl, TextDraw
    call Status
    jp ClearPlot

Wipe:
    call BeginEdit
    call ResetNet
    jp PlotNow

; Direction keys, B = newly pressed ones.  A held key repeats.
Move:
    ldh a, [hPad]
    and $F0
    jr z, .rest
    ld c, a
    ld a, b
    and $F0
    ld a, 12            ; frames until a held key repeats ...
    jr nz, .go
    ldh a, [hRepeat]
    dec a
    ldh [hRepeat], a
    ret nz
    ld a, 4             ; ... and between repeats
.go
    ldh [hRepeat], a
    ld a, 1
    ldh [hShow], a
    ld hl, hX
    bit PAD_RIGHT, c
    call nz, .up
    bit PAD_LEFT, c
    call nz, .down
    inc l
    bit PAD_DOWN, c
    call nz, .up
    bit PAD_UP, c
    ret z
.down
    ld a, [hl]
    or a
    ret z
    dec [hl]
    ret
.up
    ld a, [hl]
    cp 11
    ret z
    inc [hl]
.rest
    ret

; Show one of the sprites, not the last one, with a quarter of its cells wrong.
Smudge:
    call BeginEdit
.pick
    call Random
    and $0F
    cp SPRITES
    jr nc, .pick
    ld hl, hLast
    cp [hl]
    jr z, .pick
    ld [hl], a
    ld hl, Patterns
    ld de, 18
    inc a
.find
    dec a
    jr z, .found
    add hl, de
    jr .find
.found
    ld de, wBits
    ld b, 18
.byte
    push bc
    call Random
    ld c, a
    push bc
    call Random
    pop bc
    and c               ; a bit is 1 a quarter of the time
    xor [hl]
    inc hl
    ld [de], a
    inc de
    pop bc
    dec b
    jr nz, .byte
    call LoadBits
    jp PlotNow

; A = 8 bits from a 16-bit shift register, stirred by the time of asking.
; Keeps DE and HL.
Random:
    push hl
    ldh a, [hRng]
    ld l, a
    ldh a, [hRng + 1]
    ld h, a
    ldh a, [rDIV]
    xor l
    ld l, a
    or h
    jr nz, .nonzero
    ld l, $E1
.nonzero
    ld c, 8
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
    ldh [hRng + 1], a
    ld a, l
    ldh [hRng], a
    pop hl
    ret

; ----------------------------------------------------------- remembering
; Flip the neuron that lowers the energy most, until none does.  Each flip
; lowers it by at least 1 and there are finitely many states, so this ends.
Remember:
    ld a, MODE_RECALL
    ldh [hMode], a
    xor a
    ldh [hSteps], a
    ldh [hShow], a
    dec a
    ldh [hFound], a
    call Digits
    ld hl, TextRecall
    call Status
    call ClearPlot
    call PlotStep
.flip
    call FindBest
    ldh a, [hSpeed]
    ld c, a
.wait
    push bc
    call WaitFrame
    pop bc
    ldh a, [hPress]
    bit PAD_SELECT, a
    jr nz, .stop
    dec c
    jr nz, .wait
    ldh a, [hBest]
    cp $FF
    jr z, .settled
    ldh a, [hSteps]
    cp $FF
    jr z, .counted
    ld l, a
    inc a
    ldh [hSteps], a
    ld h, HIGH(wTrace)
    ldh a, [hBest]
    ld [hl], a
.counted
    ldh a, [hBest]
    call Flip
    ldh a, [hBest]      ; show it in another colour for the next few flips
    ld l, a
    ld h, HIGH(wBoard)
    ld a, [hl]
    add T_NEW_ON - T_ON
    cp T_NEW_ON
    jr z, .colour
    ld a, T_NEW_OFF
.colour
    ld [hl], a
    ldh a, [hSteps]
    sub FLASH + 1
    call nc, Calm
    call PlotStep
    call Digits
    jr .flip

.stop
    call Wipe
    xor a
    ldh [hPress], a
    jp Drawing

.settled
    ld l, 0             ; everyday colours for all
.calm
    ld h, HIGH(wX)
    ld a, [hl]
    add T_OFF
    ld h, HIGH(wBoard)
    ld [hl], a
    inc l
    ld a, l
    cp N
    jr nz, .calm
    call FindSprite
    ld hl, TextNone
    ldh a, [hFound]
    cp $FF
    jr z, .named
    ld hl, Names
    ld de, 12
    inc a
.name
    dec a
    jr z, .named
    add hl, de
    jr .name
.named
    call Status
    ld a, MODE_SETTLED
    ldh [hMode], a
    ldh a, [hRuns]
    inc a
    ldh [hRuns], a
    xor a
    ldh [hPress], a
    jp Drawing

; The neuron of flip number A gets its everyday colour back.
Calm:
    ld l, a
    ld h, HIGH(wTrace)
    ld l, [hl]
    ld h, HIGH(wX)
    ld a, [hl]
    add T_OFF
    ld h, HIGH(wBoard)
    ld [hl], a
    ret

; Sleep until the next VBlank has been handled, then read the buttons.
; Uses A, B, C.
WaitFrame::
    halt
    nop
    ldh a, [hFrame]
    or a
    jr z, WaitFrame
    xor a
    ldh [hFrame], a
    ld a, $20           ; directions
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
