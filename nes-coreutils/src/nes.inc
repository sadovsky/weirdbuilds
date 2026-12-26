; An NROM-128 cartridge (16 KB of code, no graphics) and the pipe ports.
; The file is one flat image: the 16-byte iNES header sits just below $C000.

.org $C000 - 16
.byte "NES", $1A, 1, 0, 0, 0
.res 8

STDIN  = $4020          ; read: the next byte
STDOUT = $4020          ; write
STATUS = $4021          ; read: bit 7 a byte waits, bit 6 input failed, bit 5 plain file
STDERR = $4021          ; write
EXIT   = $4022          ; write: exit status, then jump to yourself

reset:  sei
        cld
        ldx #$FF
        txs
        jmp main

; End of input. Exit 0, or complain and exit 1 if it ended with an error.
finish: jsr check
        stx EXIT
halt:   jmp halt

check:  ldx #0
        bit STATUS      ; V is bit 6. Asking again after the end is free.
        bvc @done
@say:   lda oops,x
        beq @one
        sta STDERR
        inx
        bne @say
@one:   ldx #1
@done:  rts
