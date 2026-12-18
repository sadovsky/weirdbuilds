; Bytes $0000-$002B: the WAV's RIFF / fmt / JUNK headers, sitting on top of
; RST $00-$28. The Game Boy never executes these (the boot ROM jumps to $0100
; and the game never uses RST $00..$28).
;
; Only the chunk IDs and the fixed fmt size are emitted here. Every number
; (sizes, sample rate, ...) is a zero placeholder that tools/polyglot.py fills
; in - one place, one truth.

SECTION "riff", ROM0[$0000]
    db "RIFF"       ; $00
    dl 0            ; $04  riff size = file size - 8          (polyglot)
    db "WAVE"       ; $08
    db "fmt "       ; $0C
    dl 16           ; $10  fmt chunk size (PCM)
    dw 1            ; $14  format tag: PCM
    dw 0            ; $16  channels                           (polyglot)
    dl 0            ; $18  sample rate                        (polyglot)
    dl 0            ; $1C  byte rate                          (polyglot)
    dw 0            ; $20  block align                        (polyglot)
    dw 0            ; $22  bits per sample                    (polyglot)
    db "JUNK"       ; $24
    dl 0            ; $28  junk size = $7FF8 - $2C = $7FCC    (polyglot)
    ; $2C: JUNK payload starts. Everything up to $7FF7 - the cartridge header,
    ; all code, graphics and song data - is "junk" as far as a WAV player cares.

; The data chunk header closes bank 1 so that samples start exactly at $8000,
; the first byte of ROM bank 2.
SECTION "datahdr", ROMX[$7FF8], BANK[1]
    db "data"       ; $7FF8
    dl 0            ; $7FFC data size = file size - $8000     (polyglot)
