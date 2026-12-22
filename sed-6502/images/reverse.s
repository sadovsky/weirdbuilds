; reverse.s: read a line from the Apple 1 keyboard, print it backwards, repeat.
; Hand-assembled in reverse.woz.

KBD     = $D010
KBDCR   = $D011
DSP     = $D012
DSPCR   = $D013
buf     = $0200

        .org $0300
        LDA #$A7
        STA DSPCR
prompt: LDA #$BE        ; >
        STA DSP
        LDX #0
key:    LDA KBDCR       ; blocks inside sed until a whole line has been typed
        BPL key
        LDA KBD
        STA DSP         ; echo
        CMP #$8D
        BEQ flip
        STA buf,X
        INX
        BNE key
flip:   DEX
        BMI eol
        LDA buf,X
        STA DSP
        JMP flip
eol:    LDA #$8D
        STA DSP
        JMP prompt
