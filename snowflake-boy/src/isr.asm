; ------------------------------------------------------------- interrupts
; The hex grid.  A Game Boy background is a square grid of tiles.  In the
; blank after every scanline this handler loads SCX and SCY for the next one:
;   SCX  moves every other row of cells right by half a cell,
;   SCY  skips lines so that rows are 7/8 of a cell apart (a true hexagonal
;        grid needs 0.866).
; The values come from a table per view (tools/gen_tables.py).  It takes the
; same time on every line, 42 cycles, and is done before the next line is drawn.
SECTION "VBlankVec", ROM0[$0040]
    jp VBlank
SECTION "HBlank", ROM0[$0048]       ; runs on over the unused vectors
    push af
    push hl
    ldh a, [rLY]
    ld l, a
    ldh a, [hTab]
    ld h, a
    ld a, [hl]
    ldh [rSCX], a
    inc h
    ld a, [hl]
    ldh [rSCY], a
    pop hl
    pop af
    reti

SECTION "VBlank", ROM0
; Everything that touches video memory while the screen is on happens here,
; from a list the main program prepared, so it cannot run into the time when
; the hardware ignores writes.
VBlank:
    push af
    push bc
    push de
    push hl
    ldh a, [hView]
    ld c, a
    ld b, 0
    ld hl, LcdcTab
    add hl, bc
    ld a, [hl]
    ldh [rLCDC], a
    ld a, c
    add a
    add HIGH(ScrollTabs)
    ldh [hTab], a
    ld h, a
    ld l, 153           ; the values for line 0
    ld a, [hl]
    ldh [rSCX], a
    inc h
    ld a, [hl]
    ldh [rSCY], a
    ldh a, [hTens]
    ld [$FE02], a
    ldh a, [hOnes]
    ld [$FE06], a

    ldh a, [hJobs]
    or a
    jp nz, .cells
    ldh a, [hFadeDirty]
    or a
    jr nz, .fade
    ldh a, [hMapRow]
    cp 32
    jr nz, .maprow
    jp .done

.fade
    call SetPalettes
    jp .done

; Copy one row of the bitmap view's tile map.
.maprow
    ld c, a
    inc a
    ldh [hMapRow], a
    ld a, c             ; HL = row * 32
    rrca
    rrca
    rrca
    ld c, a
    and $E0
    ld l, a
    ld a, c
    and $03
    ld h, a
    ld d, h
    ld e, l
    ld bc, FarMap
    add hl, bc
    ld a, d
    add $9C
    ld d, a
REPT 32
    ld a, [hli]
    ld [de], a
    inc e
ENDR
    jr .done

; Draw cells: each job is a stack frame, popped with SP pointing into the list.
.cells
    ld b, a
    ld [wSP], sp
    ld sp, wJobs
.cell
    pop hl              ; far view: two pixel rows of a bitmap tile
    pop de
    ld a, e
    ld [hli], a
    ld a, d
    ld [hli], a
    ld a, e
    ld [hli], a
    ld [hl], d
    pop hl              ; middle view: a packed tile
    pop de
    ld [hl], e
    pop hl              ; near view: a hexagon (or an unused spot)
    ld [hl], d
    dec b
    jr nz, .cell
    ld hl, wSP
    ld a, [hli]
    ld h, [hl]
    ld l, a
    ld sp, hl
    xor a
    ldh [hJobs], a

.done
    ldh a, [rLY]        ; for the tests: how close to line 0 did we get?
    ld b, a
    cp 144
    jr nc, .inside
    ld b, $FF
.inside
    ldh a, [hWorstLY]
    cp b
    jr nc, .notworse
    ld a, b
    ldh [hWorstLY], a
.notworse
    ld hl, hClock
    inc [hl]
    ld a, 1
    ldh [hFrame], a
    pop hl
    pop de
    pop bc
    pop af
    reti

LcdcTab::
    db $8B              ; near:   map $9C00, tiles $9000, sprites
    db $83              ; middle: map $9800, tiles $9000, sprites
    db $9B              ; far:    map $9C00, tiles $8000, sprites
    db $89              ; title:  map $9C00, tiles $9000

; Palettes for fade step hFade.
SetPalettes::
    xor a
    ldh [hFadeDirty], a
    ldh a, [hFade]
    ld e, a
    ld d, 0
    ld hl, FadeBGP
    add hl, de
    ld a, [hl]
    ldh [rBGP], a
    ld hl, FadeOBP
    add hl, de
    ld a, [hl]
    ldh [rOBP0], a
    ldh a, [hCGB]
    or a
    ret z
    ld a, $80
    ldh [rBCPS], a
    ldh [rOCPS], a
    ldh a, [hFade]
    add a
    add a
    add a
    ld e, a
    ld hl, FadeCGB
    add hl, de
    ld c, 8
.copy
    ld a, [hli]
    ldh [rBCPD], a
    ldh [rOCPD], a
    dec c
    jr nz, .copy
    ret

FadeBGP:  db $87, $42, $01, $00     ; water black, light grey, white, edge dark grey
FadeOBP:  db $04, $04, $00, $00

MACRO RGBF ; r, g, b, step: blend towards white
    dw (\1 + (31 - \1) * \4 / 3) | (\2 + (31 - \2) * \4 / 3) << 5 | (\3 + (31 - \3) * \4 / 3) << 10
ENDM
FadeCGB:
FOR S, 4
    RGBF 1, 3, 9, S
    RGBF 14, 22, 30, S
    RGBF 31, 31, 31, S
    RGBF 6, 12, 23, S
ENDR
