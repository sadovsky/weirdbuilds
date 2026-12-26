; wc: lines, words and bytes, in 64 bits each. 21 cycles for a byte in a word.
.include "nes.inc"

oops:   .byte "wc: read error", 10, 0

bytes = $00             ; 64-bit counters, low byte first
lines = $08
words = $10
num   = $18             ; the number being printed
buf   = $20             ; its digits, the last one first
len   = $36
width = $37
code  = $38             ; exit status

; What a byte is. ODD is for control characters and bytes over $7F: 0 makes
; them parts of words (POSIX, GNU 9.5 and later), 2 skips them (GNU 9.4).
BLANK = 1
NEWLN = $80
ODD   = 0

main:   ldx #$17
        lda #0
@clear: sta 0,x
        dex
        bpl @clear
        ldy #0          ; Y is the low byte of the byte count until the end

; Two copies of one loop. Which of them we are in says whether the last
; character was part of a word, so there is no flag to keep.
gap:    bit STATUS
        bpl done
        ldx STDIN
        iny
        beq @page
@look:  lda class,x
        bne @blank
        inc words       ; a word starts here
        bne word
        ldx #words+1
        jsr carry
        jmp word
@blank: bpl gap
        bmi newline
@page:  jsr page
        jmp @look

word:   bit STATUS
        bpl done
        ldx STDIN
        iny
        beq @page
@look:  lda class,x
        beq word
        bmi newline
        lsr a           ; BLANK ends the word, ODD does not
        bcs gap
        bcc word
@page:  jsr page
        jmp @look

newline:
        inc lines
        bne gap
        ldx #lines+1
        jsr carry
        jmp gap

page:   txa             ; 256 bytes have gone by; keep X
        ldx #bytes+1
        jsr carry
        tax
        rts

carry:  inc 0,x         ; add one to the rest of a counter
        bne @done
        inx
        bne carry
@done:  rts

done:   sty bytes
        jsr check
        stx code
        ; Columns are 7 wide, or as wide as the size when that is known up
        ; front. For a plain file it is, and it is the byte count.
        ldx #bytes
        jsr digits
        lda STATUS
        and #$20
        bne @size
        lda #7
        sta len
@size:  lda len
        sta width
        ldx #lines
        jsr print
        jsr space
        ldx #words
        jsr print
        jsr space
        ldx #bytes
        jsr print
        lda #10
        sta STDOUT
        ldx code
        stx EXIT
        jmp halt

space:  lda #' '
        sta STDOUT
        rts

print:  jsr digits      ; the counter at X, right-aligned
        lda width
        sec
        sbc len
        bcc @start
        beq @start
        tax
@pad:   jsr space
        dex
        bne @pad
@start: ldx len
@digit: dex
        lda buf,x
        sta STDOUT
        txa
        bne @digit
        rts

; Counter at X to decimal. This CPU has no decimal mode, so: divide by ten,
; one bit at a time, until nothing is left.
digits: ldy #0
@copy:  lda 0,x
        sta num,y
        inx
        iny
        cpy #8
        bne @copy
        lda #0
        sta len
@next:  lda #0
        ldy #64
@bit:   asl num
        rol num+1
        rol num+2
        rol num+3
        rol num+4
        rol num+5
        rol num+6
        rol num+7
        rol a
        cmp #10
        bcc @less
        sbc #10
        inc num
@less:  dey
        bne @bit
        ora #'0'
        ldx len
        sta buf,x
        inc len
        ldx #7
        lda #0
@more:  ora num,x
        dex
        bpl @more
        tax
        bne @next
        rts

.align 256
class:  .res 9, ODD
        .byte BLANK, NEWLN, BLANK, BLANK, BLANK
        .res 18, ODD
        .byte BLANK
        .res 94, 0
        .res 129, ODD

.include "end.inc"
