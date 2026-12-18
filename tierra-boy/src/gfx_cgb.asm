; ------------------------------------------------------------ CGB path
SECTION "GfxCGB", ROM0

; VBlank, CGB: start an HBlank DMA of one half of the shadow buffer
; (128 blocks of 16 bytes, one per scanline of the soup area).  The two
; halves alternate, so the whole soup is refreshed every two frames.
StartHDMA::
    ldh a, [rHDMA5]
    bit 7, a
    ret z               ; previous transfer still running
    ldh a, [hHalf]
    xor 1
    ldh [hHalf], a
    jr nz, .second
    ld a, HIGH(SHADOW)
    ldh [rHDMA1], a
    ld a, HIGH(VRAM_SOUP)
    jr .start
.second
    ld a, HIGH(SHADOW + $800)
    ldh [rHDMA1], a
    ld a, HIGH(VRAM_SOUP + $800)
.start
    ldh [rHDMA3], a
    xor a
    ldh [rHDMA2], a
    ldh [rHDMA4], a
    ld a, $FF           ; HBlank mode, 128 blocks
    ldh [rHDMA5], a
    ret

; Stop a running HBlank DMA (before the cartridge RAM bank is switched).
StopHDMA::
    ldh a, [hIsCGB]
    or a
    ret z
    ldh a, [rHDMA5]
    bit 7, a
    ret nz
    xor a
    ldh [rHDMA5], a
    ret

; A = first palette index * 8, HL = data, B = byte count
LoadBGPal::
    or $80
    ldh [rBCPS], a
.loop
    ld a, [hli]
    ldh [rBCPD], a
    dec b
    jr nz, .loop
    ret

LoadOBJPal::
    or $80
    ldh [rOCPS], a
.loop
    ld a, [hli]
    ldh [rOCPD], a
    dec b
    jr nz, .loop
    ret

MACRO RGB
    dw (\1) | ((\2) << 5) | ((\3) << 10)
ENDM

CGBPalettes::
    ; 0 soup: free, ancestor-like, parasite-like, other
    RGB 2, 2, 7
    RGB 6, 26, 8
    RGB 31, 5, 5
    RGB 31, 26, 4
    ; 1 text (glyphs are colour 2)
    RGB 0, 0, 3
    RGB 12, 12, 16
    RGB 31, 31, 31
    RGB 31, 31, 31
    ; 2..4 legend text in the class colours
    RGB 0, 0, 3
    RGB 0, 0, 0
    RGB 6, 26, 8
    RGB 0, 0, 0
    RGB 0, 0, 3
    RGB 0, 0, 0
    RGB 31, 5, 5
    RGB 0, 0, 0
    RGB 0, 0, 3
    RGB 0, 0, 0
    RGB 31, 26, 4
    RGB 0, 0, 0
CGBPalettesEnd::
CGBObjPalette::
    RGB 0, 0, 0
    RGB 10, 10, 14
    RGB 31, 31, 31
    RGB 31, 31, 31
CGBObjPaletteEnd::
