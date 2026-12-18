; Ray's 80-instruction ancestor.  The bytes are assembled at build time
; from src/ancestor.tierra by tools/asm_tierra.py (see the Makefile), so
; the ROM and the Python reference always share one source.
SECTION "Ancestor", ROM0
Ancestor::
INCLUDE "ancestor.inc"
AncestorEnd::
    ASSERT AncestorEnd - Ancestor == ANC_LEN
