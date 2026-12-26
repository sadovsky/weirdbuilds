; cat: standard input to standard output. 15 cycles a byte.
.include "nes.inc"

oops:   .byte "cat: read error", 10, 0

copy:   lda STDIN
        sta STDOUT
main:   bit STATUS      ; blocks until there is a byte or never will be
        bmi copy
        jmp finish

.include "end.inc"
