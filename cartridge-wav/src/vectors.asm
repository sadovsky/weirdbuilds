; RST $30/$38 and the interrupt vectors: the part of the low area the game may use.
; (RST $00-$28 are covered by the RIFF header in riff.asm.)

SECTION "rst30", ROM0[$0030]
; rst $30 = "call hl": used for jump-table dispatch.
    jp hl

SECTION "rst38", ROM0[$0038]
; $FF is `rst $38`, and unused ROM is padded with $FF, so any stray jump lands here.
    jp Crash

SECTION "int_vblank", ROM0[$0040]
    jp VBlankISR
SECTION "int_stat", ROM0[$0048]
    reti
SECTION "int_timer", ROM0[$0050]
    reti
SECTION "int_serial", ROM0[$0058]
    reti
SECTION "int_joypad", ROM0[$0060]
    reti
