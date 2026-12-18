; ------------------------------------------------------------------- PRNG
; xorshift16 (7, 9, 8).  DIV is only ever used to *seed* this (title
; screen); the generator itself is called by the VM alone, so a run is a
; pure function of the seed and the instruction count.
SECTION "Rng", ROM0

; Out: HL = new state, A = L.  Preserves BC, DE.
Rand::
    ld hl, wRng
    ld a, [hli]
    ld h, [hl]
    ld l, a
    ld a, h             ; x ^= x << 7
    rra
    ld a, l
    rra
    xor h
    ld h, a
    ld a, l             ; x ^= x >> 9
    rra
    ld a, h
    rra
    xor l
    ld l, a
    xor h               ; x ^= x << 8
    ld h, a
    ld a, l
    ld [wRng], a
    ld a, h
    ld [wRng + 1], a
    ld a, l
    ret

; [HL] (16-bit countdown) = (Rand & [DE]) + 1
Reload::
    push hl
    push de
    call Rand
    pop de
    ld a, [de]
    and l
    ld c, a
    inc de
    ld a, [de]
    and h
    ld b, a
    inc bc
    pop hl
    ld [hl], c
    inc hl
    ld [hl], b
    ret

; A = mutation rate 0..3.  Loads the masks and restarts the countdowns.
SetRate::
    ld [wMutOn], a
    ld c, a
    add a
    add c
    add a               ; * 6
    add LOW(RateTable)
    ld l, a
    ld h, HIGH(RateTable)
    ld de, wMaskCosmic
    ld b, 6
.copy
    ld a, [hli]
    ld [de], a
    inc de
    dec b
    jr nz, .copy
    ld a, [wMutOn]
    or a
    ret z
    ld hl, wCosmic
    ld de, wMaskCosmic
    call Reload
    ld hl, wCopy
    ld de, wMaskCopy
    call Reload
    ld hl, wFlaw
    ld de, wMaskFlaw
    jp Reload

; A cosmic ray: flip one opcode bit of a random soup cell.
CosmicRay::
    call Rand
    ld a, h
    and $0F
    or HIGH(wSoup)
    ld d, a
    ld e, l
    call Rand
    and 7
    add LOW(BitTable)
    ld l, a
    ld h, HIGH(BitTable)
    ld a, [de]
    xor [hl]
    or $80
    ld [de], a
    call InvalidateDE
    ld hl, wCosmic
    ld de, wMaskCosmic
    jp Reload

SECTION "RngTables", ROM0, ALIGN[5]
RateTable::             ; cosmic mask, copy mask, flaw mask
    dw $0000, $0000, $0000      ; off
    dw $FFFF, $3FFF, $FFFF      ; low
    dw $3FFF, $07FF, $7FFF      ; "Ray"
    dw $07FF, $00FF, $0FFF      ; high
BitTable::
    db 1, 2, 4, 8, 16, 1, 4, 16
