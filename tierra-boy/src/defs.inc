; ---------------------------------------------------------------- hardware
DEF rP1    EQU $FF00
DEF rDIV   EQU $FF04
DEF rIF    EQU $FF0F
DEF rNR52  EQU $FF26
DEF rLCDC  EQU $FF40
DEF rSTAT  EQU $FF41
DEF rSCY   EQU $FF42
DEF rSCX   EQU $FF43
DEF rLY    EQU $FF44
DEF rLYC   EQU $FF45
DEF rBGP   EQU $FF47
DEF rOBP0  EQU $FF48
DEF rOBP1  EQU $FF49
DEF rWY    EQU $FF4A
DEF rWX    EQU $FF4B
DEF rKEY1  EQU $FF4D
DEF rVBK   EQU $FF4F
DEF rHDMA1 EQU $FF51
DEF rHDMA2 EQU $FF52
DEF rHDMA3 EQU $FF53
DEF rHDMA4 EQU $FF54
DEF rHDMA5 EQU $FF55
DEF rBCPS  EQU $FF68
DEF rBCPD  EQU $FF69
DEF rOCPS  EQU $FF6A
DEF rOCPD  EQU $FF6B
DEF rIE    EQU $FFFF

DEF LCDC_SOUP_TOP EQU $87   ; LCD on, BG on, OBJ on 8x16, tiles $8800 (soup)
DEF LCDC_SOUP_BOT EQU $97   ; same, tiles $8000 (font) for the stats rows
DEF LCDC_TEXT     EQU $F1   ; full-screen window, tiles $8000, OBJ off

DEF PAD_A      EQU $01
DEF PAD_B      EQU $02
DEF PAD_SELECT EQU $04
DEF PAD_START  EQU $08
DEF PAD_RIGHT  EQU $10
DEF PAD_LEFT   EQU $20
DEF PAD_UP     EQU $40
DEF PAD_DOWN   EQU $80

; ---------------------------------------------------------------- Tierra
; These must match tools/tierra_ref.py.
DEF SOUP_SIZE  EQU 4096
DEF MAXC       EQU 96       ; creature slots
DEF REC        EQU 32       ; bytes per creature record
DEF SLICE      EQU 24       ; instructions per time slice
DEF LAZY       EQU 128      ; slices without a divide before reaping
DEF MIN_SIZE   EQU 12
DEF RESERVE    EQU 819      ; cells the reaper keeps free (20%)
DEF MAX_TPL    EQU 8
DEF ANC_LEN    EQU 80

; creature record offsets
DEF C_FLAGS  EQU 0
DEF C_QPOS   EQU 1
DEF C_START  EQU 2
DEF C_LEN    EQU 4
DEF C_MOVED  EQU 5
DEF C_DSTART EQU 6
DEF C_DLEN   EQU 8
DEF C_ERR    EQU 9
DEF C_IP     EQU 10
DEF C_AX     EQU 12
DEF C_BX     EQU 14
DEF C_CX     EQU 16
DEF C_DX     EQU 18
DEF C_SP     EQU 20
DEF C_GEN    EQU 21
DEF C_STACK  EQU 22
DEF C_IDLE   EQU 30
DEF C_WORK   EQU 28         ; bytes 2..29 are mirrored in HRAM while running

DEF SHADOW     EQU $A000    ; tile shadow buffer (cartridge RAM bank 0)
DEF SAVE_BASE  EQU $A000    ; save block (cartridge RAM bank 1)
DEF VRAM_SOUP  EQU $8800    ; 256 soup tiles, $8800-$97FF

DEF DMG_TILES_PER_FRAME EQU 5
DEF CGB_TILES_PER_FRAME EQU 24
DEF N_MARKERS  EQU 5        ; IP marker sprites
