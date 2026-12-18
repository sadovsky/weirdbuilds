; Milestone 1: no game. Blank the screen and sleep forever.
INCLUDE "hw.inc"

SECTION "wram", WRAM0[$C000]
wState:: db
wCrash:: db

SECTION "main", ROM0[$0150]
Start::
    di
    ld sp, $E000
.waitvbl
    ldh a, [rLY]
    cp 144
    jr c, .waitvbl
    xor a
    ldh [rLCDC], a          ; LCD off -> blank screen
    ldh [rIE], a
    ldh [rNR52], a          ; APU off: the cartridge itself is silent
    ld [wCrash], a
    ld a, 1
    ld [wState], a          ; "booted" flag for the tests
.forever
    halt                    ; IME=0 and IE=0: never wakes
    nop
    jr .forever

VBlankISR::
    reti

Crash::
    di
    ld a, $38
    ld [wCrash], a
.hang
    jr .hang
