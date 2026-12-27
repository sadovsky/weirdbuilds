; ------------------------------------------------------------- the network
; Every neuron listens to every other one.  Instead of adding up 144 links
; whenever a neuron is looked at, the sum of each neuron (its field) is kept
; and corrected when one flips: one row of the table, 144 additions.
SECTION "Net", ROM0

; Everything off.  Fields are the thresholds, energy is 0.
ResetNet::
    ld hl, wX
    ld bc, ThresholdLo
    ld de, ThresholdHi
.neuron
    xor a
    ld [hl], a
    inc h
    ld a, [bc]
    inc bc
    ld [hl], a
    inc h
    ld a, [de]
    inc de
    ld [hl], a
    inc h
    ld [hl], T_OFF
    dec h
    dec h
    dec h
    inc l
    ld a, l
    cp N
    jr nz, .neuron
    xor a
    ldh [hEnergy], a
    ldh [hEnergy + 1], a
    ldh [hOn], a
    ret

; Flip neuron A.  Uses everything.
Flip::
    ld l, a
    ld h, HIGH(wX)
    ld a, [hl]
    xor 1
    ld [hl], a
    push af             ; NZ: it is on now
    push hl
    inc h
    ld e, [hl]          ; DE = its field
    inc h
    ld d, [hl]
    inc h
    or a
    jr z, .went_off
    ld [hl], T_ON
    ldh a, [hOn]
    inc a
    ldh [hOn], a
    ldh a, [hEnergy]    ; switching on lowers the energy by the field
    sub e
    ldh [hEnergy], a
    ldh a, [hEnergy + 1]
    sbc d
    ldh [hEnergy + 1], a
    jr .row
.went_off
    ld [hl], T_OFF
    ldh a, [hOn]
    dec a
    ldh [hOn], a
    ldh a, [hEnergy]    ; switching off gives it back
    add e
    ldh [hEnergy], a
    ldh a, [hEnergy + 1]
    adc d
    ldh [hEnergy + 1], a
.row
    pop hl
    ld h, 0             ; DE = Weights + neuron * 144
    ld d, h
    ld e, l
    add hl, hl
    add hl, hl
    add hl, hl
    add hl, de
    add hl, hl
    add hl, hl
    add hl, hl
    add hl, hl
    ld de, Weights
    add hl, de
    ld d, h
    ld e, l
    ld hl, wFieldLo
    pop af
    jr z, .subtract
.add
    ld a, [de]
    inc de
    ld c, a
    add a
    sbc a
    ld b, a             ; BC = the link, sign extended
    ld a, [hl]
    add c
    ld [hl], a
    inc h
    ld a, [hl]
    adc b
    ld [hl], a
    dec h
    inc l
    ld a, l
    cp N
    jr nz, .add
    ret
.subtract
    ld a, [de]
    inc de
    ld c, a
    add a
    sbc a
    ld b, a
    ld a, [hl]
    sub c
    ld [hl], a
    inc h
    ld a, [hl]
    sbc b
    ld [hl], a
    dec h
    inc l
    ld a, l
    cp N
    jr nz, .subtract
    ret

; hBest = the neuron whose flip lowers the energy most (the first of equals),
; $FF if no flip lowers it: the network is at rest.
FindBest::
    ld a, $FF
    ldh [hBest], a
    ld bc, 0            ; the gain to beat
    ld hl, wX
.neuron
    inc h
    ld e, [hl]
    inc h
    ld d, [hl]
    dec h
    dec h
    ld a, [hl]
    or a
    jr z, .off
    xor a               ; on: it gains by switching off if its field is negative
    sub e
    ld e, a
    sbc a
    sub d
    ld d, a
.off
    bit 7, d
    jr nz, .next
    ld a, c
    sub e
    ld a, b
    sbc d
    jr nc, .next
    ld b, d
    ld c, e
    ld a, l
    ldh [hBest], a
.next
    inc l
    ld a, l
    cp N
    jr nz, .neuron
    ret

; Make the network show wBits.
LoadBits::
    call ResetNet
    ld de, wBits
    ld l, 0             ; neuron
.byte
    ld a, [de]
    inc de
    ld b, 8
.bit
    add a
    jr nc, .off
    push af
    push bc
    push de
    push hl
    ld a, l
    call Flip
    pop hl
    pop de
    pop bc
    pop af
.off
    inc l
    dec b
    jr nz, .bit
    ld a, l
    cp N
    jr nz, .byte
    ret

; hFound = the sprite the network shows exactly, or $FF.
FindSprite::
    ld hl, wX           ; pack the neurons into wBits
    ld de, wBits
.byte
    ld b, 8
.bit
    ld a, [hl]
    inc l
    rrca                ; into the carry
    rl c
    dec b
    jr nz, .bit
    ld a, c
    ld [de], a
    inc de
    ld a, l
    cp N
    jr nz, .byte
    ld hl, Patterns
    ld b, 0
.sprite
    ld de, wBits
    ld c, 18
    push hl
.compare
    ld a, [de]
    inc de
    cp [hl]
    jr nz, .differs
    inc hl
    dec c
    jr nz, .compare
    pop hl
    ld a, b
    ldh [hFound], a
    ret
.differs
    pop hl
    ld de, 18
    add hl, de
    inc b
    ld a, b
    cp SPRITES
    jr nz, .sprite
    ld a, $FF
    ldh [hFound], a
    ret
