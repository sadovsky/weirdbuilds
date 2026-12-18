; ---------------------------------------------------------- memory manager
; Ownership lives in the soup itself: bits 5-6 of each cell hold the size
; class of the creature that owns it (0 = free).  The allocator is a first
; fit over those bits; write protection is a range check against the
; creature's own block and its daughter block (see OpMovIAB in vm.asm).
SECTION "Mem", ROM0

; A = creature id -> HL = its record.  Preserves BC, DE.
RecHL::
    ld l, a
    rrca
    rrca
    rrca
    and $1F
    add HIGH(wTable)
    ld h, a
    ld a, l
    rrca
    rrca
    rrca
    and $E0
    ld l, a
    ret

; A = size -> C = class bits ($20 ancestor-like, $40 parasite-like, $60 other)
SizeClassBits::
    ld c, $40
    cp 60
    ret c
    ld c, $60
    cp 72
    ret c
    cp 89
    ret nc
    ld c, $20
    ret

; Flag the tiles covering HL..HL+B-1 for redraw.
DirtyRange::
    ld a, 1
    ld [wAnyDirty], a
.loop
    ld a, l
    rrca
    rrca
    and $0F
    ld e, a
    ld a, h
    swap a
    and $F0
    or e
    ld e, a
    ld d, HIGH(wDirty)
    ld a, 1
    ld [de], a
    ld a, l
    and 3
    ld c, a
    ld a, 4
    sub c
    ld c, a             ; cells until the next tile column
    ld a, b
    sub c
    ret c
    ret z
    ld b, a
    ld a, l
    add c
    ld l, a
    jr nc, .loop
    inc h
    jr .loop

; Release DE (12-bit start), B cells.
FreeBlock::
    ld hl, wFree
    ld a, [hl]
    add b
    ld [hli], a
    jr nc, .nc
    inc [hl]
.nc
    ld a, d
    or HIGH(wSoup)
    ld d, a
    ld hl, wHint
    ld a, e
    sub [hl]
    inc hl
    ld a, d
    sbc [hl]
    jr nc, .keep
    ld a, d
    ld [hld], a
    ld [hl], e
.keep
    ld h, d
    ld l, e
    ld c, 0
    ; fall through

; Set the class bits of HL..HL+B-1 to C and mark the tiles dirty.
MarkBlock::
    push hl
    push bc
    call DirtyRange
    pop bc
    pop hl
.loop
    ld a, [hl]
    and $9F
    or c
    ld [hli], a
    dec b
    jr nz, .loop
    ret

; First fit.  A = size.  Out: carry set and HL = block start if found.
; The answer is the lowest address with A free cells in a row, exactly as
; a plain scan from address 0 would give, but found faster:
;  - wHint is a lower bound for the first free cell, so start there;
;  - each candidate window is checked from its top end down, and a used
;    cell found there rules out every start up to and including it.
FirstFit::
    ld c, a
    ld hl, wHint
    ld a, [hli]
    ld h, [hl]
    ld l, a
.skip
    ld a, [hli]
    and $60
    jr nz, .skip
    dec hl
    bit 4, h
    jr nz, .fail        ; stopped on the guard byte: nothing free
    ld a, l
    ld [wHint], a
    ld a, h
    ld [wHint + 1], a
.candidate
    ld a, l
    add c
    ld e, a
    ld a, h
    adc 0
    ld d, a             ; DE = end of the window
    cp HIGH(wSoup) + $10
    jr c, .fits
    jr nz, .fail
    ld a, e
    or a
    jr nz, .fail
.fits
    ld h, d
    ld l, e
    ld b, c
.down
    dec hl
    ld a, [hl]
    and $60
    jr nz, .used
    dec b
    jr nz, .down
    ld a, [wHint]       ; found; HL = start
    cp l
    jr nz, .found
    ld a, [wHint + 1]
    cp h
    jr nz, .found
    ld a, e
    ld [wHint], a
    ld a, d
    ld [wHint + 1], a
.found
    scf
    ret
.used
    inc hl              ; next candidate: the first free cell above it
.skip2
    ld a, [hli]
    and $60
    jr nz, .skip2
    dec hl
    bit 4, h
    jr z, .candidate
.fail
    or a
    ret

; Allocate A cells for creature C ($FF = nobody).  Reaps until the block
; fits and 20% of the soup stays free.  Out: carry set, HL = block start.
Alloc::
    ld [wASize], a
    ld a, c
    ld [wAMe], a
.loop
    ld a, [wASize]
    add LOW(RESERVE)
    ld e, a
    ld a, HIGH(RESERVE)
    adc 0
    ld d, a
    ld hl, wFree
    ld a, [hli]
    sub e
    ld a, [hl]
    sbc d
    jr c, .reap
    ld a, [wASize]
    call FirstFit
    jr c, .got
.reap
    ld a, [wAMe]
    ld c, a
    call Reap
    jr c, .loop
    or a
    ret
.got
    push hl
    ld a, [wASize]
    ld b, a
    call SizeClassBits
    call MarkBlock
    ld a, [wASize]
    ld b, a
    ld hl, wFree
    ld a, [hl]
    sub b
    ld [hli], a
    jr nc, .nb
    dec [hl]
.nb
    pop hl
    scf
    ret

; Create a creature: DE = start (12-bit), B = length, C = caller id,
; wNGen = generation.  Out: A = slot.
NewCreature::
    push de
    push bc
    ld a, [wNpop]
    cp MAXC
    call nc, Reap
    ld hl, wTable
    ld de, REC
    ld c, 0
.find
    ld a, [hl]
    or a
    jr z, .slot
    add hl, de
    inc c
    jr .find
.slot
    push hl
    ld b, REC
    xor a
.zero
    ld [hli], a
    dec b
    jr nz, .zero
    pop hl
    ld a, c
    ld [wNSlot], a
    pop bc
    pop de
    ld [hl], 1          ; C_FLAGS
    inc l
    ld a, [wQTail]
    ld [hli], a         ; C_QPOS
    push hl
    ld l, a
    ld h, HIGH(wQueue)
    ld a, [wNSlot]
    ld [hl], a
    ld hl, wQTail
    inc [hl]
    pop hl
    ld a, e
    ld [hli], a         ; C_START
    ld a, d
    ld [hli], a
    ld [hl], b          ; C_LEN
    ld a, l
    add C_IP - C_LEN
    ld l, a
    ld a, e
    ld [hli], a         ; C_IP
    ld [hl], d
    ld a, l
    add C_GEN - C_IP - 1
    ld l, a
    ld a, [wNGen]
    ld [hl], a
    ld hl, wNpop
    inc [hl]
    ld a, [wNSlot]
    ret

; Drop a fresh ancestor into the soup (boot and the Start button).
Inject::
    ld a, ANC_LEN
    ld c, $FF
    call Alloc
    ret nc
    push hl
    ld de, Ancestor
    ld b, ANC_LEN
.copy
    ld a, [de]
    or $20
    ld [hli], a
    inc de
    dec b
    jr nz, .copy
    call InvalidateAll
    pop de
    ld a, d
    and $0F
    ld d, a
    xor a
    ld [wNGen], a
    ld a, [wNpop]
    push af
    ld b, ANC_LEN
    ld c, $FF
    call NewCreature
    ld c, a
    pop af
    or a
    ret nz
    ld a, c
    ld [wCur], a
    ld a, SLICE
    ld [wSlice], a
    ret
