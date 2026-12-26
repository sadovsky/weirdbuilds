; -------------------------------------------------------------- drawing
; The current front list becomes jobs for the VBlank handler, a frame's worth
; at a time.  A job (10 bytes) redraws one cell in all three views:
;   dw bitmap address, db low plane, high plane
;   dw middle map address, db middle tile, near tile
;   dw near map address
SECTION "Draw", ROM0

DrawFront::
    ldh a, [hCount]
    ldh [hLeft], a
    xor a
    ldh [hSrc], a
    ldh a, [hCur]
    ldh [hSrc + 1], a
.batch
    ldh a, [hLeft]
    or a
    ret z
    ld b, a
    cp CELLS_PER_FRAME
    jr c, .few
    ld b, CELLS_PER_FRAME
.few
    ldh a, [hLeft]
    sub b
    ldh [hLeft], a
    ld de, wJobs
    push bc
.cell
    push bc
    ld hl, hSrc
    ld a, [hli]
    ld h, [hl]
    ld l, a
    ld a, [hli]
    ld b, [hl]
    inc hl
    ld c, a
    ld a, l
    ldh [hSrc], a
    ld a, h
    ldh [hSrc + 1], a
    ld h, b
    ld l, c
    call BuildJob
    pop bc
    dec b
    jr nz, .cell
    pop bc
    ld a, b
    ldh [hJobs], a      ; hand over
.wait
    call WaitFrame
    ldh a, [hJobs]
    or a
    jr nz, .wait
    jr .batch

; HL = cell address, DE = job (wJobs is page aligned and shorter than a page)
; With H = $C0 + row/4 and L = (row & 3) * 64 + column:
BuildJob:
    ; --- far view: $8000 + (row/4)*256 + (column/4)*16 + (row & 3)*4
    ld a, l
    swap a
    and $0C
    ld b, a
    ld a, l
    and $3C
    add a
    add a
    or b
    ld [de], a
    inc e
    ld a, h
    sub $40
    ld [de], a
    inc e
    push hl
    push de
    ld a, l             ; colours of the four cells in this bitmap byte
    and $FC
    ld l, a
    ld de, 0
REPT 4
    ld a, [hli]
    add a
    rl d
    add a
    rl e
ENDR
    ld h, HIGH(Double)
    ld a, LOW(Double)
    add e
    ld l, a
    ld b, [hl]
    ld a, LOW(Double)
    add d
    ld l, a
    ld c, [hl]
    pop de
    pop hl
    ld a, b
    ld [de], a
    inc e
    ld a, c
    ld [de], a
    inc e
    ; --- middle view: $9800 + (row/2)*32 + column/2
    ld a, l
    and $3F
    srl a
    bit 7, l
    jr z, .even
    or $20
.even
    ld b, a
    ld a, h
    rrca
    rrca
    ld c, a
    and $C0
    or b
    ld [de], a
    inc e
    ld a, c
    and $03
    or $98
    ld [de], a
    inc e
    push hl             ; tile = colours of the 2x2 block in base 3
    ld a, l
    and $BE
    or $41
    ld l, a             ; bottom right
    ld a, [hl]
    rlca
    rlca
    and 3
    ld c, a
MACRO DIGIT
    ld a, [hl]
    rlca
    rlca
    and 3
    ld b, a
    ld a, c
    add a
    add c
    add b
    ld c, a
ENDM
    dec l               ; bottom left
    DIGIT
    ld a, l
    xor $41
    ld l, a             ; top right
    DIGIT
    dec l               ; top left
    DIGIT
    pop hl
    ld a, c
    ld [de], a
    inc e
    ; --- near view: $9C00 + (row - 16)*32 + column - 16
    ldh a, [hFresh]
    rlca
    rlca
    add BIG - 1
    ld [de], a
    inc e
    ldh a, [hView]
    or a
    jr nz, .junk        ; not in use any more: write somewhere harmless
    ld a, h
    and $0F
    ld b, a
    ld a, l
    and $C0
    srl b
    rra
    ld c, a             ; BC = row * 32
    ld a, l
    and $3F
    add c
    ld c, a
    ld a, b
    adc 0
    ld b, a
    ld a, c
    add LOW($9C00 - 16 * 33)
    ld [de], a
    inc e
    ld a, b
    adc HIGH($9C00 - 16 * 33)
    ld [de], a
    inc e
    ret
.junk
    ld a, LOW($8000 + TILE_JUNK * 16)
    ld [de], a
    inc e
    ld a, HIGH($8000 + TILE_JUNK * 16)
    ld [de], a
    inc e
    ret

; Pick the view in which a snowflake of the current radius fits the screen.
ChooseView::
    ldh a, [hRadius]
    ld b, a
    ldh a, [hGen]
    add b
    ld b, VIEW_NEAR
    cp NEAR_RADIUS + 1
    jr c, .chosen
    inc b
    cp MID_RADIUS + 1
    jr c, .chosen
    inc b
.chosen
    ldh a, [hView]
    cp b
    ret z
    ld a, b
    cp VIEW_FAR
    jr z, .far
    ldh [hView], a      ; middle view; $9C00 is off screen from the next frame
    call WaitFrame
    xor a
    ldh [hMapRow], a    ; so it can be refilled for the far view, a row a frame
    ret
.far
    ldh a, [hMapRow]
    cp 32
    jr z, .ready
    call WaitFrame
    jr .far
.ready
    ld a, VIEW_FAR
    ldh [hView], a
    ret

; Generation number -> tiles of the two digits.
SetDigits::
    ldh a, [hGen]
    ld bc, 0
.tens
    cp 10
    jr c, .ones
    sub 10
    inc c
    jr .tens
.ones
    ld e, a
    ld d, 0
    ld hl, DigitTiles
    add hl, bc
    ld a, [hl]
    ld b, a
    ld hl, DigitTiles
    add hl, de
    ld a, [hl]
    ldh [hOnes], a
    ld a, b
    ldh [hTens], a
    ret
