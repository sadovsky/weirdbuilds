; ------------------------------------------------------------------ slicer
; Round robin in slot order, fixed slices of SLICE instructions.
SECTION "Slicer", ROM0

; Make sure wCur names a creature with slice left.  Out: Z if the soup is
; empty.  A creature that has had LAZY slices without dividing is reaped.
SlicerNext::
    ld a, [wNpop]
    or a
    ret z
    ld a, [wSlice]
    or a
    ret nz
    ld a, [wCur]
    ld c, a
.scan
    inc c
    ld a, c
    cp MAXC
    jr c, .inrange
    ld c, 0
.inrange
    ld a, c
    call RecHL
    ld a, [hl]
    or a
    jr z, .scan
    ld a, l
    add C_IDLE
    ld l, a
    inc [hl]
    ld a, [hl]
    cp LAZY
    jr c, .found
    push bc
    ld a, c
    call Kill
    pop bc
    ld a, [wNpop]
    or a
    ret z
    jr .scan
.found
    ld a, c
    ld [wCur], a
    ld a, SLICE
    ld [wSlice], a
    or a
    ret

; Run up to B instructions (at most what is left of the current slice).
; The instruction counter and the cosmic-ray countdown are settled once
; per burst; a burst is cut short so that it ends exactly when a cosmic
; ray is due, which keeps the order of PRNG draws identical to stepping
; one instruction at a time.
RunBurst::
    push bc
    call SlicerNext
    pop bc
    ret z
    ld a, [wSlice]
    cp b
    jr nc, .keep
    ld b, a
.keep
    ld a, [wMutOn]
    or a
    jr z, .nocosmic
    ld a, [wCosmic + 1]
    or a
    jr nz, .nocosmic
    ld a, [wCosmic]
    or a
    jr z, .nocosmic     ; 0 counts as 65536
    cp b
    jr nc, .nocosmic
    ld b, a
.nocosmic
    ld a, b
    ld [wBurstN], a
    ; load the creature's registers into HRAM
    ld a, [wCur]
    call RecHL
    inc l
    inc l
FOR N, C_WORK
    ld a, [hli]
    ldh [hCre + N], a
ENDR
    ld a, [wBurstN]
    call VMRun
    ; and store them back
    ld a, [wCur]
    call RecHL
    inc l
    inc l
FOR N, C_WORK
    ldh a, [hCre + N]
    ld [hli], a
ENDR
    ld a, [wBurstN]
    ld b, a
    ld hl, wSlice
    ld a, [hl]
    sub b
    ld [hl], a
    ld hl, wTotal
    ld a, [hl]
    add b
    ld [hli], a
    jr nc, .counted
    inc [hl]
    jr nz, .counted
    inc hl
    inc [hl]
    jr nz, .counted
    inc hl
    inc [hl]
.counted
    ld a, [wMutOn]
    or a
    ret z
    ld hl, wCosmic
    ld a, [hl]
    sub b
    ld [hli], a
    ld a, [hl]
    sbc 0
    ld [hld], a
    or [hl]
    ret nz
    jp CosmicRay
