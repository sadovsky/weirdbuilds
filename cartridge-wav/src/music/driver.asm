; A tiny APU sequencer: four independent channel streams, one tick per VBlank.
;
; Per channel: an order list (dw pattern pointers, ended by `dw 0, loop_target`)
; and patterns made of
;     db note, frames       note 0 = rest (CH4: drum number)
;     db $FE, a, b          set instrument bytes (CH1/2: duty, envelope; CH3: volume)
;     db $FF                end of pattern
INCLUDE "hw.inc"
INCLUDE "freq.inc"

DEF CH_SIZE EQU 7
; struct offsets: 0 wait, 1-2 pattern ptr, 3-4 order ptr, 5 inst A, 6 inst B

SECTION "music_ram", WRAM0
wCh: ds 4 * CH_SIZE

SECTION "music_driver", ROM0

MusicInit::
    ld a, $80
    ldh [rNR52], a          ; APU on
    ld a, $77
    ldh [rNR50], a
    ld a, $FF
    ldh [rNR51], a
    xor a
    ldh [rNR10], a
    ldh [rNR12], a
    ldh [rNR22], a
    ldh [rNR30], a          ; CH3 DAC off while loading wave RAM
    ldh [rNR42], a
    ld hl, WaveData
    ld c, LOW(rWAVE)
    ld b, 16
.wave
    ld a, [hli]
    ldh [c], a
    inc c
    dec b
    jr nz, .wave
    ld a, $80
    ldh [rNR30], a
    ld de, ChanInit
    ld hl, wCh
    ld bc, 4 * CH_SIZE
    jp MemCopy

MusicUpdate::
    ld a, [wSfx]
    and a
    jr z, .nosfx
    dec a
    ld [wSfx], a
    jr nz, .nosfx
    ldh [rNR10], a          ; sound effect over: sweep off again
    ldh [rNR12], a
.nosfx
    ld hl, wCh
    ld b, 0
.chan
    push hl
    push bc
    call UpdateChannel
    pop bc
    pop hl
    ld de, CH_SIZE
    add hl, de
    inc b
    ld a, b
    cp 4
    jr nz, .chan
    ret

; HL = channel struct, B = channel index (0-3)
UpdateChannel:
    dec [hl]
    ret nz
    push hl                 ; struct base
    inc hl
    ld a, [hli]
    ld e, a
    ld d, [hl]              ; DE = pattern ptr, HL = base + 2
.read
    ld a, [de]
    inc de
    cp $FF
    jr z, .endpat
    cp $FE
    jr z, .setinst
    ; a note: A = note, next byte = duration in frames
    ld c, a
    ld a, [de]
    inc de
    pop hl
    ld [hli], a             ; wait
    ld a, e
    ld [hli], a
    ld a, d
    ld [hli], a             ; pattern ptr
    inc hl
    inc hl                  ; HL = base + 5 (instrument)
    ld a, b
    and a
    jr z, NoteCh1
    dec a
    jr z, NoteCh2
    dec a
    jr z, NoteCh3
    jp NoteCh4
.setinst
    push hl
    inc hl
    inc hl
    inc hl
    ld a, [de]
    inc de
    ld [hli], a
    ld a, [de]
    inc de
    ld [hl], a
    pop hl
    jr .read
.endpat
    inc hl                  ; HL = base + 3 (order ptr)
    ld a, [hli]
    ld e, a
    ld a, [hld]
    ld d, a                 ; DE = order ptr
.nextorder
    ld a, [de]
    inc de
    ld c, a
    ld a, [de]
    inc de
    push af
    or c
    jr nz, .gotpat
    pop af
    ; dw 0, target: jump within the order list
    ld a, [de]
    inc de
    ld c, a
    ld a, [de]
    ld d, a
    ld e, c
    jr .nextorder
.gotpat
    ld a, e
    ld [hli], a
    ld a, d
    ld [hld], a             ; save order ptr, HL = base + 3
    pop af
    ld d, a
    ld e, c                 ; DE = new pattern
    dec hl                  ; HL = base + 2
    jr .read

; C = note, HL -> instrument bytes
NoteCh1:
    ld a, [wSfx]
    and a
    ret nz                  ; a sound effect owns CH1 right now
    ld a, c
    and a
    jr nz, .on
    ldh [rNR12], a          ; rest: DAC off
    ret
.on
    ld a, [hli]
    ldh [rNR11], a
    ld a, [hl]
    ldh [rNR12], a
    call GetFreq
    ld a, e
    ldh [rNR13], a
    ld a, d
    or $80
    ldh [rNR14], a
    ret

NoteCh2:
    ld a, c
    and a
    jr nz, .on
    ldh [rNR22], a
    ret
.on
    ld a, [hli]
    ldh [rNR21], a
    ld a, [hl]
    ldh [rNR22], a
    call GetFreq
    ld a, e
    ldh [rNR23], a
    ld a, d
    or $80
    ldh [rNR24], a
    ret

; The wave channel steps through 32 samples per period, so the same period
; value sounds one octave lower than on the pulse channels.
NoteCh3:
    ld a, c
    and a
    jr nz, .on
    ldh [rNR32], a          ; rest: mute
    ret
.on
    xor a
    ldh [rNR30], a          ; DAC off/on before retrigger (avoids DMG wave RAM corruption)
    ld a, $80
    ldh [rNR30], a
    ld a, [hl]
    ldh [rNR32], a
    call GetFreq
    ld a, e
    ldh [rNR33], a
    ld a, d
    or $80
    ldh [rNR34], a
    ret

NoteCh4:
    ld a, c
    and a
    ret z
    dec a
    add a
    ld e, a
    ld d, 0
    ld hl, DrumTable
    add hl, de
    ld a, [hli]
    ldh [rNR42], a
    ld a, [hl]
    ldh [rNR43], a
    ld a, $80
    ldh [rNR44], a
    ret

; C = note (1..72) -> DE = 11-bit period
GetFreq:
    ld a, c
    add a
    ld e, a
    ld d, 0
    ld hl, FreqTable
    add hl, de
    ld a, [hli]
    ld e, a
    ld d, [hl]
    ret

FreqTable:
    freq_table

DrumTable:          ; NR42 (envelope), NR43 (polynomial counter)
    db $B1, $57     ; 1 kick
    db $A2, $33     ; 2 snare
    db $51, $11     ; 3 hi-hat

WaveData:           ; one cycle, 32 x 4-bit: a soft triangle for the bass
    db $01, $23, $45, $67, $89, $AB, $CD, $EF
    db $FE, $DC, $BA, $98, $76, $54, $32, $10

EmptyPat:
    db $FF

ChanInit:
    db 1
    dw EmptyPat, Order1
    db $80, $A5     ; lead: 50% duty
    db 1
    dw EmptyPat, Order2
    db $40, $72     ; arpeggio: 25% duty, short pluck
    db 1
    dw EmptyPat, Order3
    db $40, 0       ; bass: 50% volume
    db 1
    dw EmptyPat, Order4
    db 0, 0
