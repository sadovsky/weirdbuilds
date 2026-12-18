; NOTE CATCH - the game inside the WAV.
; Title screen with the looping song; START begins a small catch-the-notes game.
INCLUDE "hw.inc"

DEF STATE_BOOT  EQU 0
DEF STATE_TITLE EQU 1
DEF STATE_PLAY  EQU 2
DEF STATE_OVER  EQU 3

DEF DRAW_HUD    EQU $01     ; redraw score + lives
DEF DRAW_PRESS  EQU $02     ; show "PRESS START"
DEF DRAW_BLANK  EQU $04     ; hide "PRESS START"
DEF DRAW_OVER   EQU $08     ; show "GAME OVER"

DEF PLAYER_Y    EQU 144     ; OAM Y (screen y = Y - 16)
DEF PLAYER_STEP EQU 4
DEF NOTE_COUNT  EQU 3
DEF CATCH_TOP   EQU 136     ; note Y range in which it can be caught
DEF CATCH_END   EQU 150     ; at or below this it is a miss
DEF MAX_SPEED   EQU 4

DEF DMA_LEN     EQU 10

DEF MAP         EQU $9800
DEF PRESS_POS   EQU MAP + 12 * 32 + 4

SECTION "wram", WRAM0[$C000]
wState::       db
wCrash::       db           ; $38 if we ever land in RST $38
wFrame::       db
wDraw::        db           ; pending VRAM work for the next VBlank (DRAW_*)
wKeys::        db
wKeysPressed:: db
wScore::       dw           ; BCD, low byte first
wHiScore::     dw
wLives::       db
wSpeed::       db
wCatches::     db
wRng::         db
wPlayerX::     db           ; OAM X of the left half (screen x = X - 8)
wNotes::       ds NOTE_COUNT * 3    ; y (0 = waiting), x, spawn delay
wSfx::         db           ; frames for which CH1 belongs to a sound effect

SECTION "oam", WRAM0[$C100]
wOAM::         ds 160

SECTION "hram", HRAM
hVBlank:       db
hDMA:          ds DMA_LEN

SECTION "main", ROM0[$0150]
Start::
    di
    ld sp, $E000
    call LcdOff
    ld a, 1
    ld [$2000], a           ; MBC5: ROM bank 1 at $4000 (never changes)
    ld hl, $C000
    ld bc, $1000
    ld d, 0
    call MemSet
    ; OAM DMA routine must run from HRAM
    ld de, DMARoutine
    ld hl, hDMA
    ld bc, DMARoutineEnd - DMARoutine
    call MemCopy
    xor a
    ldh [hVBlank], a
    ; graphics
    ld hl, $8000
    ld bc, $1800
    ld d, 0
    call MemSet
    ld de, SpriteTiles
    ld hl, $8000
    ld bc, SpriteTilesEnd - SpriteTiles
    call MemCopy
    ld de, FontTiles
    ld hl, $8200            ; tile index = ASCII code
    ld bc, FontTilesEnd - FontTiles
    call MemCopy
    ld hl, $FE00
    ld bc, 160
    ld d, 0
    call MemSet
    ld a, $E4
    ldh [rBGP], a
    ldh [rOBP0], a
    call MusicInit
    call DrawTitle
    xor a
    ldh [rIF], a
    inc a
    ldh [rIE], a            ; VBlank only
    ei

MainLoop:
    call WaitVBlank
    call VBlankDraw
    call ReadJoypad
    call MusicUpdate
    ld a, [wState]
    add a
    ld l, a
    ld h, 0
    ld de, StateTable
    add hl, de
    ld a, [hli]
    ld h, [hl]
    ld l, a
    rst $30                 ; call hl
    ld hl, wFrame
    inc [hl]
    jr MainLoop

StateTable:
    dw StateNone, StateTitle, StatePlay, StateOver

StateNone:
    ret

; ---------------------------------------------------------------- title ----
StateTitle:
    ld a, [wFrame]
    and $1F
    jr nz, .noblink
    ld a, [wFrame]
    and $20
    ld a, DRAW_PRESS
    jr z, .set
    ld a, DRAW_BLANK
.set
    ld hl, wDraw
    or [hl]
    ld [hl], a
.noblink
    ld a, [wKeysPressed]
    and KEY_START
    ret z
    ; fall through

StartGame:
    call LcdOff
    call ClearMap
    ld de, StrHud
    ld hl, MAP
    call PrintStr
    ld hl, wScore
    xor a
    ld [hli], a
    ld [hl], a
    ld [wCatches], a
    ld a, 3
    ld [wLives], a
    ld a, 1
    ld [wSpeed], a
    ld a, 80
    ld [wPlayerX], a
    ldh a, [rDIV]
    and a
    jr nz, .seeded
    ld a, $A7
.seeded
    ld [wRng], a
    ; notes: all waiting, staggered spawn delays
    ld hl, wNotes
    ld a, 20
    ld c, NOTE_COUNT
.notes
    ld [hl], 0
    inc hl
    ld [hl], 0
    inc hl
    ld [hli], a
    add 45
    dec c
    jr nz, .notes
    call DrawHud
    call BuildOAM
    xor a
    ld [wDraw], a
    ld a, STATE_PLAY
    ld [wState], a
    jp LcdOn

; ----------------------------------------------------------------- play ----
StatePlay:
    ld a, [wKeys]
    ld b, a
    ld a, [wPlayerX]
    bit 5, b                ; left
    jr z, .noleft
    sub PLAYER_STEP
    cp 8
    jr nc, .noleft
    ld a, 8
.noleft
    bit 4, b                ; right
    jr z, .noright
    add PLAYER_STEP
    cp 153
    jr c, .noright
    ld a, 152
.noright
    ld [wPlayerX], a
    call UpdateNotes
    ld a, [wState]
    cp STATE_OVER
    jr nz, .alive
    xor a                   ; game over: clear the remaining notes off the screen
    ld [wNotes], a
    ld [wNotes + 3], a
    ld [wNotes + 6], a
.alive
    jp BuildOAM

UpdateNotes:
    ld hl, wNotes
    ld c, NOTE_COUNT
.loop
    ld a, [hl]              ; y
    and a
    jr nz, .active
    ; waiting to spawn
    inc hl
    inc hl
    dec [hl]                ; delay
    jr nz, .waiting
    call Random
    and $7F
    add 20                  ; X 20..147
    dec hl
    ld [hld], a             ; x
    ld [hl], 24             ; y: just under the HUD
    inc hl
    inc hl
.waiting
    inc hl
    jr .next
.active
    ld b, a
    ld a, [wSpeed]
    add b
    ld [hl], a
    cp CATCH_TOP
    jr c, .skip
    cp CATCH_END
    jr nc, .miss
    ; in the catch zone: note spans [nx, nx+7], basket spans [px, px+15]
    inc hl
    ld a, [hld]
    ld b, a
    ld a, [wPlayerX]
    ld d, a
    ld a, b
    sub d
    add 7
    cp 23                   ; 0 <= nx - px + 7 < 23
    jr nc, .skip
    call OnCatch
    jr .despawn
.miss
    call OnMiss
.despawn
    xor a
    ld [hli], a             ; y = 0
    inc hl
    call Random
    and $3F
    add 24
    ld [hli], a             ; delay 24..87 frames
    jr .next
.skip
    inc hl
    inc hl
    inc hl
.next
    dec c
    jr nz, .loop
    ret

; Both handlers only touch A (HL and C belong to UpdateNotes).
OnCatch:
    ld a, [wScore]
    add 1
    daa
    ld [wScore], a
    ld a, [wScore + 1]
    adc 0
    daa
    ld [wScore + 1], a
    ld a, [wCatches]
    inc a
    ld [wCatches], a
    and 15                  ; every 16 catches the notes fall faster
    jr nz, .nospeed
    ld a, [wSpeed]
    cp MAX_SPEED
    jr nc, .nospeed
    inc a
    ld [wSpeed], a
.nospeed
    ld a, [wDraw]
    or DRAW_HUD
    ld [wDraw], a
    ; blip: rising sweep on CH1
    ld a, $16
    ldh [rNR10], a
    ld a, $80
    ldh [rNR11], a
    ld a, $F1
    ldh [rNR12], a
    ld a, $83               ; ~1048 Hz
    ldh [rNR13], a
    ld a, $87
    ldh [rNR14], a
    ld a, 8
    ld [wSfx], a
    ret

OnMiss:
    ; buzz: falling sweep on CH1
    ld a, $1E
    ldh [rNR10], a
    ld a, $40
    ldh [rNR11], a
    ld a, $F2
    ldh [rNR12], a
    ld a, $D6               ; ~220 Hz
    ldh [rNR13], a
    ld a, $86
    ldh [rNR14], a
    ld a, 14
    ld [wSfx], a
    ld a, [wDraw]
    or DRAW_HUD
    ld [wDraw], a
    ld a, [wLives]
    dec a
    ld [wLives], a
    ret nz
    ; out of lives
    ld a, STATE_OVER
    ld [wState], a
    ld a, [wDraw]
    or DRAW_OVER | DRAW_PRESS
    ld [wDraw], a
    ; new high score? (compare high byte first)
    push hl
    ld a, [wHiScore + 1]
    ld h, a
    ld a, [wScore + 1]
    cp h
    jr c, .nohi
    jr nz, .newhi
    ld a, [wHiScore]
    ld h, a
    ld a, [wScore]
    cp h
    jr c, .nohi
.newhi
    ld a, [wScore]
    ld [wHiScore], a
    ld a, [wScore + 1]
    ld [wHiScore + 1], a
.nohi
    pop hl
    ret

BuildOAM:
    ld hl, wOAM
    ld a, PLAYER_Y
    ld [hli], a
    ld a, [wPlayerX]
    ld b, a
    ld [hli], a
    ld a, 1
    ld [hli], a
    xor a
    ld [hli], a
    ld a, PLAYER_Y
    ld [hli], a
    ld a, b
    add 8
    ld [hli], a
    ld a, 2
    ld [hli], a
    xor a
    ld [hli], a
    ld de, wNotes
    ld c, NOTE_COUNT
.note
    ld a, [de]              ; y (0 hides the sprite)
    inc de
    ld [hli], a
    ld a, [de]
    inc de
    inc de
    ld [hli], a
    ld a, 3
    ld [hli], a
    xor a
    ld [hli], a
    dec c
    jr nz, .note
    ret

; ------------------------------------------------------------ game over ----
StateOver:
    ld a, [wKeysPressed]
    and KEY_START
    ret z
    call LcdOff
    call DrawTitle
    ret

; --------------------------------------------------------------- screen ----
; Draw the title screen. LCD must be off; turns it back on.
DrawTitle:
    call ClearMap
    ld hl, wOAM
    ld bc, 160
    ld d, 0
    call MemSet
    ld de, StrTitle1
    ld hl, MAP + 3 * 32 + 3
    call PrintStr
    ld de, StrTitle2
    ld hl, MAP + 5 * 32 + 0
    call PrintStr
    ld de, StrTitle3
    ld hl, MAP + 8 * 32 + 1
    call PrintStr
    ld de, StrTitle4
    ld hl, MAP + 10 * 32 + 1
    call PrintStr
    ld de, StrPress
    ld hl, PRESS_POS
    call PrintStr
    ld de, StrHi
    ld hl, MAP + 16 * 32 + 6
    call PrintStr
    ld a, [wHiScore + 1]
    call PrintBCD
    ld a, [wHiScore]
    call PrintBCD
    xor a
    ld [wDraw], a
    ld [wFrame], a
    ld a, STATE_TITLE
    ld [wState], a
    ; fall through

LcdOn:
    xor a
    ldh [hVBlank], a
    ld a, LCDC_ON
    ldh [rLCDC], a
    ret

; Safe LCD off: only ever switch it off during VBlank.
LcdOff:
    ldh a, [rLCDC]
    add a
    ret nc                  ; already off
.wait
    ldh a, [rLY]
    cp 144
    jr c, .wait
    xor a
    ldh [rLCDC], a
    ret

ClearMap:
    ld hl, MAP
    ld bc, $400
    ld d, " "
    jp MemSet

; Runs right after VBlank starts: all VRAM writes while the LCD is on happen here.
VBlankDraw:
    ld a, [wDraw]
    and a
    ret z
    ld b, a
    xor a
    ld [wDraw], a
    bit 0, b
    call nz, DrawHud
    bit 2, b
    jr z, .noblank
    ld de, StrBlank
    ld hl, PRESS_POS
    call PrintStr
.noblank
    bit 1, b
    jr z, .nopress
    ld de, StrPress
    ld hl, PRESS_POS
    call PrintStr
.nopress
    bit 3, b
    ret z
    ld de, StrOver
    ld hl, MAP + 8 * 32 + 5
    jp PrintStr

; Preserves B.
DrawHud:
    ld hl, MAP + 6
    ld a, [wScore + 1]
    call PrintBCD
    ld a, [wScore]
    call PrintBCD
    ld a, [wLives]
    add "0"
    ld [MAP + 19], a
    ret

; Print A as two BCD digits at HL. Clobbers C.
PrintBCD:
    ld c, a
    swap a
    and $0F
    add "0"
    ld [hli], a
    ld a, c
    and $0F
    add "0"
    ld [hli], a
    ret

; DE = zero-terminated string, HL = tilemap address.
PrintStr:
    ld a, [de]
    inc de
    and a
    ret z
    ld [hli], a
    jr PrintStr

; -------------------------------------------------------------- helpers ----
WaitVBlank:
    halt
    nop
    ldh a, [hVBlank]
    and a
    jr z, WaitVBlank
    xor a
    ldh [hVBlank], a
    ret

VBlankISR::
    push af
    call hDMA
    ld a, 1
    ldh [hVBlank], a
    pop af
    reti

DMARoutine:
    ld a, HIGH(wOAM)
    ldh [rDMA], a
    ld a, 40
.wait
    dec a
    jr nz, .wait
    ret
DMARoutineEnd:
    ASSERT DMARoutineEnd - DMARoutine == DMA_LEN

; wKeys = Down Up Left Right Start Select B A (1 = held)
ReadJoypad:
    ld a, $20
    ldh [rP1], a            ; d-pad
    ldh a, [rP1]
    ldh a, [rP1]
    cpl
    and $0F
    swap a
    ld b, a
    ld a, $10
    ldh [rP1], a            ; buttons
    ldh a, [rP1]
    ldh a, [rP1]
    ldh a, [rP1]
    ldh a, [rP1]
    cpl
    and $0F
    or b
    ld b, a
    ld a, $30
    ldh [rP1], a
    ld a, [wKeys]
    xor b
    and b
    ld [wKeysPressed], a
    ld a, b
    ld [wKeys], a
    ret

; 8-bit Galois LFSR (period 255). Only touches A.
Random:
    ld a, [wRng]
    srl a
    jr nc, .noxor
    xor $B8
.noxor
    ld [wRng], a
    ret

; HL = dest, BC = count, D = value
MemSet::
    ld a, d
    ld [hli], a
    dec bc
    ld a, b
    or c
    jr nz, MemSet
    ret

; DE = source, HL = dest, BC = count
MemCopy::
    ld a, [de]
    inc de
    ld [hli], a
    dec bc
    ld a, b
    or c
    jr nz, MemCopy
    ret

; Landing pad for RST $38 (stray jump into $FF padding). Silence = audible failure.
Crash::
    di
    ld a, $38
    ld [wCrash], a
    xor a
    ldh [rNR52], a
.hang
    jr .hang

; ----------------------------------------------------------------- data ----
StrTitle1: db "CARTRIDGE.WAV", 0
StrTitle2: db "ONE FILE, TWO LIVES", 0
StrTitle3: db "THIS GAME IS A WAV", 0
StrTitle4: db "OF ITS OWN MUSIC.", 0
StrPress:  db "PRESS START", 0
StrBlank:  db "           ", 0
StrOver:   db "GAME OVER", 0
StrHi:     db "HI ", 0
StrHud:    db "SCORE 0000   LIVES 3", 0

SECTION "gfx", ROMX, BANK[1]
SpriteTiles:
    ; 0: blank
    ds 16, 0
    ; 1: basket, left half
    dw `30000000
    dw `30000000
    dw `32222222
    dw `31111111
    dw `03111111
    dw `03111111
    dw `00333333
    dw `00000000
    ; 2: basket, right half
    dw `00000003
    dw `00000003
    dw `22222223
    dw `11111113
    dw `11111130
    dw `11111130
    dw `33333300
    dw `00000000
    ; 3: falling note
    dw `00003300
    dw `00003330
    dw `00003033
    dw `00003003
    dw `00003000
    dw `03333000
    dw `33333000
    dw `03330000
SpriteTilesEnd:

FontTiles:
    INCBIN "font.2bpp"
FontTilesEnd:
