; sierpinski.s: prints a title and a Sierpinski triangle on the Apple 1 display.
; A cell is lit when (column AND row) = 0. Hand-assembled in sierpinski.woz.

DSP     = $D012
DSPCR   = $D013
row     = $10

        .org $0300
        LDA #$A7        ; bit 2 turns $D012 from "direction" into "data"
        STA DSPCR
        LDX #0
title:  LDA msg,X
        BEQ start
        JSR echo
        INX
        BNE title
start:  LDA #15
        STA row
line:   LDX #0
cell:   TXA
        AND row
        BEQ star
        LDA #$A0        ; space
        BNE put
star:   LDA #$AA        ; *
put:    JSR echo
        INX
        CPX #16
        BCC cell
        LDA #$8D        ; return
        JSR echo
        DEC row
        BPL line
done:   JMP done        ; a jump to itself stops the emulator
echo:   BIT DSP
        BMI echo
        STA DSP
        RTS
msg:    .byte "6502 IN SED", $0D, 0     ; with bit 7 set
