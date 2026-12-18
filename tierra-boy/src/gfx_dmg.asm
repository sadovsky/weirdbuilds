; ------------------------------------------------------------- rendering
; The soup is 64x64 cells, each a 2x2 pixel block.  A tile covers 4x4
; cells; the 256 soup tiles are unique and live at $8800-$97FF.  Tiles are
; composed from the soup's class bits into a shadow buffer in cartridge
; RAM.  From there:
;   DMG: a short queue of dirty tiles is copied in VBlank (this file),
;   CGB: HBlank DMA streams the whole shadow buffer (gfx_cgb.asm).
SECTION "Gfx", ROM0

; Compose soup tile A into the shadow buffer.
ComposeTile::
    ld e, a
    swap a
    and $0F
    or HIGH(wSoup)
    ld h, a             ; 256 cells per tile row
    ld a, e
    and $0F
    add a
    add a
    ld l, a             ; 4 cells per tile column
    ld a, e
    swap a
    ld d, a
    and $F0
    ld [wShPtr], a
    ld a, d
    and $0F
    or HIGH(SHADOW)
    ld [wShPtr + 1], a
    ld a, 4
    ldh [hRow], a
.row
    ld de, 0
REPT 4
    ld a, [hli]         ; bit 6 -> high plane, bit 5 -> low plane
    add a
    add a
    rl e
    add a
    rl d
ENDR
    push hl
    ld h, HIGH(DoubleTbl)
    ld l, d
    ld b, [hl]
    ld l, e
    ld c, [hl]
    ld hl, wShPtr
    ld a, [hli]
    ld h, [hl]
    ld l, a
    ld a, b             ; each cell row is two pixel rows
    ld [hli], a
    ld a, c
    ld [hli], a
    ld a, b
    ld [hli], a
    ld a, c
    ld [hli], a
    ld a, l
    ld [wShPtr], a
    pop hl
    ld a, l
    add 60
    ld l, a
    ldh a, [hRow]
    dec a
    ldh [hRow], a
    jr nz, .row
    ret

; Compose a few dirty tiles per frame.  On DMG they are also queued for the
; VBlank copy.
ComposeDirty::
    ld a, [wAnyDirty]
    or a
    ret z
    ld b, CGB_TILES_PER_FRAME
    ldh a, [hIsCGB]
    or a
    jr nz, .go
    ld a, [wDQCount]    ; previous batch not copied yet
    or a
    ret nz
    ld b, DMG_TILES_PER_FRAME
.go
    ld a, [wScanPos]
    ld e, a
    ld c, 0
    ld d, 0             ; tiles queued
.scan
    ld h, HIGH(wDirty)
    ld l, e
    ld a, [hl]
    or a
    jr z, .next
    ld [hl], 0
    push bc
    push de
    ld a, e
    call ComposeTile
    pop de
    pop bc
    ld hl, wDQ
    ld a, d
    cp DMG_TILES_PER_FRAME
    jr nc, .noqueue
    add l
    ld l, a
    ld [hl], e
.noqueue
    inc d
    dec b
    jr z, .out
.next
    inc e
    dec c
    jr nz, .scan
    xor a               ; a whole pass with quota to spare: all clean
    ld [wAnyDirty], a
.out
    ld a, e
    ld [wScanPos], a
    ldh a, [hIsCGB]
    or a
    ret nz
    ld a, d
    ld [wDQCount], a
    ret

; Mark every tile dirty.
DirtyAll::
    ld hl, wDirty
    ld a, 1
    ld [wAnyDirty], a
    ld b, 0
.loop
    ld [hli], a
    dec b
    jr nz, .loop
    ret

; VBlank, DMG: copy the queued tiles from the shadow buffer to VRAM.
CopyQueuedTiles::
    ld a, [wDQCount]
    or a
    ret z
    ld b, a
    xor a
    ld [wDQCount], a
    ld hl, wDQ
.tile
    ld a, [hli]
    push hl
    swap a
    ld c, a
    and $F0
    ld e, a
    ld l, a
    ld a, c
    and $0F
    ld c, a
    or HIGH(SHADOW)
    ld d, a
    ld a, c
    add HIGH(VRAM_SOUP)
    ld h, a
REPT 16
    ld a, [de]
    inc e
    ld [hli], a
ENDR
    pop hl
    dec b
    jr nz, .tile
    ret

SECTION "DoubleTbl", ROM0, ALIGN[8]
DoubleTbl::             ; 4 bits -> each bit doubled
    db $00, $03, $0C, $0F, $30, $33, $3C, $3F
    db $C0, $C3, $CC, $CF, $F0, $F3, $FC, $FF
