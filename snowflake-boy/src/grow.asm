; -------------------------------------------------------------- the rule
; A cell freezes when exactly one of its six neighbours is frozen.
;
; Every cell counts its frozen neighbours.  Only cells next to the ones that
; froze last can change, so a generation is two passes over that list:
;   1. each of them adds 1 to the count of its six neighbours;
;   2. each neighbour that is still water and whose count is exactly 1 freezes
;      and goes on the next list.
; Pass 2 reads counts and writes only colours, so the whole generation
; sees the same moment without a second copy of the grid.  And a count of
; exactly 1 means only one cell on the list touches it, so none is listed
; twice.
;
; Neighbours, as address offsets (64 cells to a row).  Odd rows are drawn half
; a cell to the right, so "up" and "down" mean different columns:
;       even row              odd row
;     -65   -64             -64   -63
;   -1    o    +1         -1    o    +1
;     +63   +64             +64   +65
SECTION "Grow", ROM0

; \1 = macro to run at each neighbour (HL points at it), 2-7 = steps
MACRO AROUND
    ld bc, \2
    add hl, bc
    \1
FOR I, 3, 8
IF \<I> == 1
    inc hl
ELIF \<I> == 2
    inc hl
    inc hl
ELSE
    ld bc, \<I>
    add hl, bc
ENDC
    \1
ENDR
ENDM

MACRO COUNT_ONE
    inc [hl]
ENDM

MACRO FREEZE_IF_ONE
    ld a, [hl]
    dec a
    call z, FreezeCell
ENDM

; HL = cell, DE = end of the next list
FreezeCell:
    ldh a, [hFresh]
    inc a               ; colour, and keep the count of 1
    ld [hl], a
    ld a, l
    ld [de], a
    inc de
    ld a, h
    ld [de], a
    inc de
    ret

; Work out generation hGen from the cells in the current list.
Grow::
    call SetFresh
    ldh a, [hCount]
    ldh [hLeft], a
    ldh a, [hCur]
    ld d, a
    ld e, 0
.pass1
    ld a, [de]
    ld l, a
    inc de
    ld a, [de]
    ld h, a
    inc de
    bit 6, l            ; odd row?
    jr nz, .odd1
    AROUND COUNT_ONE, -65, 1, 63, 2, 62, 1
    jr .next1
.odd1
    AROUND COUNT_ONE, -64, 1, 62, 2, 63, 1
.next1
    ldh a, [hLeft]
    dec a
    ldh [hLeft], a
    jr nz, .pass1

    ldh a, [hCount]
    ldh [hLeft], a
    xor a
    ldh [hSrc], a
    ldh a, [hCur]
    ldh [hSrc + 1], a
    xor HIGH(wFront0) ^ HIGH(wFront1)
    ldh [hCur], a
    ld d, a
    ld e, 0
.pass2
    ldh a, [hSrc]
    ld l, a
    ldh a, [hSrc + 1]
    ld h, a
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
    bit 6, l
    jp nz, .odd2
    AROUND FREEZE_IF_ONE, -65, 1, 63, 2, 62, 1
    jp .next2
.odd2
    AROUND FREEZE_IF_ONE, -64, 1, 62, 2, 63, 1
.next2
    ldh a, [hLeft]
    dec a
    ldh [hLeft], a
    jp nz, .pass2
    ; cells listed = (DE - list) / 2, at most 186
    ldh a, [hCur]
    cpl
    inc a
    add d
    rra                 ; bit 8 -> carry
    ld a, e
    rra
    ldh [hCount], a
    ret

; Colour of a generation: bands of four, white then light.
SetFresh::
    ldh a, [hGen]
    and 4
    ld a, $80
    jr z, .set
    ld a, $40
.set
    ldh [hFresh], a
    ret
