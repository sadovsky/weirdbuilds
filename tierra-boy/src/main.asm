; Tierra Boy -- Tom Ray's Tierra on a Game Boy.
; main.asm: header, init, interrupts, main loop, turbo.
INCLUDE "defs.inc"
INCLUDE "ram.asm"

SECTION "VBlankVec", ROM0[$0040]
    jp VBlankISR
SECTION "StatVec", ROM0[$0048]
    jp StatISR

SECTION "Header", ROM0[$0100]
    nop
    jp Start
    ds $150 - @, 0      ; logo, title and checksums are written by rgbfix

; Test / demo configuration.  The test-suite patches these bytes in a copy
; of the ROM; a normal build shows the title screen and seeds from DIV.
SECTION "Config", ROM0[$0150]
CfgAuto::    db 0       ; 1: skip the title screen and use the values below
CfgSeed::    dw $ACE1
CfgRate::    db 2       ; 0 off, 1 low, 2 Ray, 3 high
CfgLimitOn:: db 0       ; 1: stop (pause, hDone = 1) after CfgLimit instructions
CfgLimit::   dl 0
CfgTurbo::   db 0
CfgStatic::  db 0       ; 1: fill the soup with noise and do not run (renderer test)

SECTION "Main", ROM0
Start:
    di
    ld sp, wStackTop
    cp $11
    ld a, 0
    jr nz, .dmg
    inc a
.dmg
    ldh [hIsCGB], a
.waitvb
    ldh a, [rLY]
    cp 145
    jr nz, .waitvb
    xor a
    ldh [rLCDC], a
    ldh [rNR52], a      ; sound off
    ldh [rIF], a
    ldh [rIE], a
    ; clear WRAM (below the stack) and the HRAM variables
    ld hl, wSoup
    ld bc, wStack - wSoup
    call ClearMem
    ldh a, [hIsCGB]
    ld b, a
    ld hl, hCre
    ld c, hTmp - hCre + 1
    xor a
.clrh
    ld [hli], a
    dec c
    jr nz, .clrh
    ld a, b
    ldh [hIsCGB], a
    or a
    jr z, .nospeed
    ld a, $30           ; CGB: switch to double speed
    ldh [rP1], a
    ld a, 1
    ldh [rKEY1], a
    stop
.nospeed
    ; cartridge RAM on, bank 0 = tile shadow buffer
    ld a, $0A
    ld [$0000], a
    xor a
    ld [$4000], a
    ld hl, SHADOW       ; clears the jump cache too
    ld bc, $2000
    call ClearMem
    call InitVideo
    ld a, $60
    ld [wSentinel], a
    ; interrupts: VBlank + LYC
    ld a, 127
    ldh [rLYC], a
    ld a, $40
    ldh [rSTAT], a
    ld a, LCDC_TEXT
    ldh [hLcdcTop], a
    ldh [hLcdcBot], a
    ld a, 1
    ldh [hMode], a
    xor a
    ldh [rIF], a
    ld a, 3
    ldh [rIE], a
    ld a, LCDC_TEXT
    ldh [rLCDC], a
    ei
    ld a, [CfgAuto]
    or a
    jr nz, .auto
    call TitleScreen    ; returns HL = seed, or carry set if a save was loaded
    ld a, 2
    jr nc, .init
    jr .loaded
.auto
    ld a, [CfgLimitOn]
    ld [wLimitOn], a
    ld hl, CfgLimit
    ld de, wLimit
    ld b, 4
.cpl
    ld a, [hli]
    ld [de], a
    inc de
    dec b
    jr nz, .cpl
    ld a, [CfgTurbo]
    ld [wTurbo], a
    ld a, [CfgStatic]
    ld [wStatic], a
    ld hl, CfgSeed
    ld a, [hli]
    ld h, [hl]
    ld l, a
    ld a, [CfgRate]
.init
    call InitVM
    ld a, [wStatic]
    or a
    call nz, StaticSoup
.loaded
    call DirtyAll
    call EnterSoupView
    call UpdateStats

MainLoop:
    ldh a, [hFrameFlag]
    or a
    call nz, FrameTasks
    ldh a, [hPaused]
    or a
    jr nz, .paused
    ld b, SLICE
    ld a, [wLimitOn]
    or a
    jr z, .run
    call LimitRemain
    jr nz, .run
    ld a, 1             ; limit reached: stop and tell the test harness
    ldh [hPaused], a
    ldh [hDone], a
    jr MainLoop
.run
    call RunBurst
    jr MainLoop
.paused
    ld a, [wStepReq]
    or a
    jr z, MainLoop
    dec a
    ld [wStepReq], a
    ld b, 1
    call RunBurst
    jr MainLoop

; B = min(SLICE, wLimit - wTotal); Z if the limit has been reached.
LimitRemain:
    ld hl, wTotal
    ld a, [wLimit]
    sub [hl]
    ld c, a
    inc hl
    ld a, [wLimit + 1]
    sbc [hl]
    ld b, a
    inc hl
    ld a, [wLimit + 2]
    sbc [hl]
    ld e, a
    inc hl
    ld a, [wLimit + 3]
    sbc [hl]
    or e
    or b
    ld b, SLICE
    ret nz
    ld a, c
    cp SLICE
    jr nc, .full
    ld b, a
    or a
    ret
.full
    or a
    ret

; HL = seed, A = mutation rate
InitVM:
    push af
    ld a, h
    or l
    jr nz, .seeded
    ld hl, $ACE1
.seeded
    ld a, l
    ld [wRng], a
    ld a, h
    ld [wRng + 1], a
    ld a, LOW(SOUP_SIZE)
    ld [wFree], a
    ld a, HIGH(SOUP_SIZE)
    ld [wFree + 1], a
    ld a, LOW(wSoup)
    ld [wHint], a
    ld a, HIGH(wSoup)
    ld [wHint + 1], a
    ld a, SLICE
    ld [wSlice], a
    pop af
    call SetRate
    ld a, [wStatic]
    or a
    ret nz
    jp Inject

; Renderer test: a soup of noise, nothing alive, paused.
StaticSoup:
    ld de, wSoup
.fill
    call Rand
    ld [de], a
    inc de
    bit 4, d
    jr z, .fill
    ld a, 1
    ldh [hPaused], a
    ldh [hDone], a
    ret

; HL = start, BC = count
ClearMem:
    xor a
    ld [hli], a
    dec bc
    ld a, b
    or c
    jr nz, ClearMem
    ret

; ------------------------------------------------------------ interrupts
VBlankISR:
    push af
    push bc
    push de
    push hl
    ldh a, [hLcdcTop]
    ldh [rLCDC], a
    ldh a, [hMode]
    or a
    jr nz, .done
    ld a, [wSaving]
    or a
    jr nz, .notiles
    ldh a, [hIsCGB]
    or a
    jr z, .dmg
    call StartHDMA
    jr .notiles
.dmg
    call CopyQueuedTiles
.notiles
    ; one stats row per frame
    ld a, [wTextDirty]
    or a
    jr z, .notext
    ld hl, $9A00
    ld de, wText
    rra
    jr c, .row
    ld hl, $9A20
    ld de, wText + 20
    xor a
    ld [wTextDirty], a
    jr .copyrow
.row
    ld a, [wTextDirty]
    and 2
    ld [wTextDirty], a
.copyrow
    ld b, 20
.txt
    ld a, [de]
    inc e
    ld [hli], a
    dec b
    jr nz, .txt
.notext
    ; cursor and IP marker sprites
    ld hl, $FE00
    ld de, wOAM
    ld b, 4 * (N_MARKERS + 1)
.oam
    ld a, [de]
    inc e
    ld [hli], a
    dec b
    jr nz, .oam
.done
    ld a, 1
    ldh [hFrameFlag], a
    ld hl, hFrame
    inc [hl]
    pop hl
    pop de
    pop bc
    pop af
    reti

; LY = 127: wait for that line's HBlank, then switch the tile data area so
; the two stats rows below the soup use the font.
StatISR:
    push af
    push bc
    ldh a, [hLcdcBot]
    ld b, a
.wait
    ldh a, [rSTAT]
    and 3
    jr nz, .wait
    ld a, b
    ldh [rLCDC], a
    pop bc
    pop af
    reti

; ----------------------------------------------------------- per frame
FrameTasks:
    xor a
    ldh [hFrameFlag], a
    call ReadJoypad
    call HandleInput
    ldh a, [hMode]
    or a
    ret nz
    ldh a, [hFrame]
    ld b, a
    ld a, [wTurbo]      ; turbo: draw only every 16th frame
    or a
    jr z, .draw
    ld a, b
    and 15
    jr nz, .nodraw
.draw
    push bc
    call ComposeDirty
    call UpdateSprites
    pop bc
.nodraw
    ld a, b
    cp 60
    ret c
    xor a
    ldh [hFrame], a
    jp UpdateStats

INCLUDE "rng.asm"
INCLUDE "mem.asm"
INCLUDE "reaper.asm"
INCLUDE "slicer.asm"
INCLUDE "vm.asm"
INCLUDE "gfx_dmg.asm"
INCLUDE "gfx_cgb.asm"
INCLUDE "ui.asm"
INCLUDE "save.asm"
INCLUDE "ancestor.asm"
