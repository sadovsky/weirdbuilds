; -------------------------------------------------------------- drawing
SECTION "VBlankVec", ROM0[$0040]
    jp VBlank

SECTION "Draw", ROM0
; All writing to video memory while the screen is on: the sprites, half the
; board, the status line or the flip counter, and one column of the plot.
VBlank:
    push af
    push bc
    push de
    push hl
    ldh a, [hLCDC]
    ldh [rLCDC], a
    call Cursor
    ldh a, [hSide]
    xor 1
    ldh [hSide], a
    jp nz, .lower
    ld hl, wBoard
    ld de, BOARD_MAP
    call SixRows
    ld hl, wStatus
    ld de, STATUS_MAP
REPT 12
    ld a, [hli]
    ld [de], a
    inc e
ENDR
    jr .plot
.lower
    ld hl, wBoard + 72
    ld de, BOARD_MAP + 6 * 32
    call SixRows
    ld hl, FLIPS_MAP
    ldh a, [hDigits]
    ld [hli], a
    ldh a, [hDigits + 1]
    ld [hli], a
    ldh a, [hDigits + 2]
    ld [hl], a
.plot
    ldh a, [hColumnAt]
    cp $FF
    jp z, .done
    ld h, 0             ; $8000 + (T_PLOT + column * 3) * 16
    ld l, a
    ld d, h
    ld e, l
    add hl, hl
    add hl, de
REPT 4
    add hl, hl
ENDR
    ld de, $8000 + T_PLOT * 16
    add hl, de
    ld de, wColumn
REPT 48
    ld a, [de]
    inc e
    ld [hli], a
ENDR
    ld a, $FF
    ldh [hColumnAt], a
.done
    ld a, 1
    ldh [hFrame], a
    ldh a, [hClock]
    inc a
    ldh [hClock], a
    ldh a, [rLY]
    cp 144
    jr c, .late         ; line 0 or later: far too long
    ld b, a
    ldh a, [hWorstLY]
    cp b
    jr nc, .out
    ld a, b
    jr .worst
.late
    ld a, $FF
.worst
    ldh [hWorstLY], a
.out
    pop hl
    pop de
    pop bc
    pop af
    reti

SixRows:                ; HL -> DE, 6 rows of 12 tiles
    ld b, 6
.row
REPT 12
    ld a, [hli]
    ld [de], a
    inc e
ENDR
    ld a, e
    add 32 - 12
    ld e, a
    jr nc, .same
    inc d
.same
    dec b
    jr nz, .row
    ret

; Sprite 0 is the cursor, 1 to 4 the corners around the sprite that was found.
Cursor:
    ldh a, [hShow]
    or a
    jr z, .hide
    ldh a, [hClock]
    and $30
    jr z, .hide         ; off for a quarter of the time
    ldh a, [hY]
    add a
    add a
    add a
    add 16 + BOARD_Y
    jr .set
.hide
    xor a
.set
    ld [$FE00], a
    ldh a, [hX]
    add a
    add a
    add a
    add 8 + BOARD_X
    ld [$FE01], a

    ldh a, [hFound]
    cp $FF
    jr z, .none
    ld b, 16 + GALLERY_Y
.third
    cp 3
    jr c, .column
    sub 3
    ld c, a
    ld a, b
    add 16
    ld b, a
    ld a, c
    jr .third
.column
    swap a
    add 8 + GALLERY_X
    ld c, a
    ld hl, $FE04
    ld a, b
    ld [hli], a
    ld [hl], c
    ld l, $08
    ld [hli], a
    ld a, c
    add 8
    ld [hl], a
    ld l, $0C
    ld a, b
    add 8
    ld [hli], a
    ld [hl], c
    ld l, $10
    ld [hli], a
    ld a, c
    add 8
    ld [hl], a
    ret
.none
    xor a
    ld [$FE04], a
    ld [$FE08], a
    ld [$FE0C], a
    ld [$FE10], a
    ret

; HL = 12 tiles for the status line.
Status::
    ld de, wStatus
    ld b, 12
.tile
    ld a, [hli]
    ld [de], a
    inc de
    dec b
    jr nz, .tile
    ret

; hSteps -> the tiles of three digits.
Digits::
    ldh a, [hSteps]
    ld b, 100
    ld hl, hDigits
    call .digit
    ld b, 10
    call .digit
    add T_ZERO
    ld [hl], a
    ret
.digit
    ld c, T_ZERO - 1
.again
    inc c
    sub b
    jr nc, .again
    add b
    ld [hl], c
    inc l
    ret

; -------------------------------------------------------- the energy plot
; A bar from the bottom, one pixel for every 768 the energy is above -16384,
; with a dark top.  Draws the bits of hMask in plot tile column A, on top of
; what wColumn holds.
Bar:
    push af
    ldh a, [hEnergy + 1]
    add 64
    ld b, 0
.third
    inc b
    sub 3
    jr nc, .third
    ld a, b             ; height, 1 to 24
    cp 24
    jr c, .atmost
    ld b, 24
.atmost
    ld a, 24
    sub b
    add a
    add LOW(wColumn)
    ld l, a
    ld h, HIGH(wColumn)
    ldh a, [hMask]
    ld c, a
    inc l
    ld a, [hl]
    or c
    ld [hl], a          ; the top pixel is colour 3
    dec l
.line
    ld a, [hl]
    or c
    ld [hli], a
    inc l
    dec b
    jr nz, .line
    pop af
    ldh [hColumnAt], a
    ret

EmptyColumn:
    ld hl, wColumn
    ld b, 48
    xor a
.byte
    ld [hli], a
    dec b
    jr nz, .byte
    ret

; While drawing: one wide bar that follows every change.
PlotNow::
    call EmptyColumn
    ld a, $FE
    ldh [hMask], a
    ld a, 1
    ldh [hPlotEnd], a
    xor a
    jr Bar

; While remembering: one line of pixels per flip.
PlotStep::
    ldh a, [hSteps]
    cp PLOT_MAX
    jr c, .fits
    ld a, PLOT_MAX
.fits
    ld b, a
    and 7
    ld c, a
    push bc
    call z, EmptyColumn
    pop bc
    ld a, $80
    inc c
.shift
    dec c
    jr z, .shifted
    srl a
    jr .shift
.shifted
    ldh [hMask], a
    ld a, b
    srl a
    srl a
    srl a
    push af
    inc a
    ldh [hPlotEnd], a
    pop af
    jr Bar

; Wipe what an earlier recall left to the right of the first tile column.
ClearPlot::
    call EmptyColumn
.column
    ldh a, [hPlotEnd]
    cp 2
    ret c
    dec a
    ldh [hPlotEnd], a
    ldh [hColumnAt], a
    call WaitFrame
    jr .column

; --------------------------------------------------------------- palettes
SetPalettes::
    ld a, %11100100
    ldh [rBGP], a
    ldh [rOBP0], a
    ldh a, [hCGB]
    or a
    ret z
    ld a, $80
    ldh [rBCPS], a
    ldh [rOCPS], a
    ld hl, BgColours
    ld b, 3 * 8
.bg
    ld a, [hli]
    ldh [rBCPD], a
    dec b
    jr nz, .bg
    ld b, 8
.obj
    ld a, [hli]
    ldh [rOCPD], a
    dec b
    jr nz, .obj
    ret

MACRO RGB               ; 0 to 31 each
    dw (\1) | (\2) << 5 | (\3) << 10
ENDM
BgColours:              ; text and small sprites
    RGB 30, 29, 26
    RGB 24, 22, 22
    RGB 17, 14, 18
    RGB 5, 4, 11
    RGB 30, 29, 26      ; board: paper, just off, just on, on
    RGB 31, 25, 18
    RGB 31, 15, 4
    RGB 5, 4, 11
    RGB 30, 29, 26      ; plot: paper, bar, -, top
    RGB 17, 26, 25
    RGB 9, 19, 19
    RGB 2, 11, 14
    RGB 0, 0, 0         ; sprites: clear, inner line, -, frame
    RGB 31, 31, 31
    RGB 31, 15, 4
    RGB 28, 6, 5
