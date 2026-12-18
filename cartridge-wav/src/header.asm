; $0100: entry point, then the cartridge header.
; The header bytes are left as zeros here: `rgbfix -v` writes the Nintendo logo
; (so the logo is never stored in this repository), title and cartridge type at
; build time; tools/polyglot.py then sets the ROM-size byte and both checksums.

SECTION "header", ROM0[$0100]
    nop
    jp Start
    ds $0150 - @, 0
