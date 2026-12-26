; Save editor: shows the cartridge's 8 KB of battery RAM as text and edits it.
;
; The save is 16 sectors of 512 bytes, and a sector is 16 rows of 32
; characters, so one screen is one disk sector.
;
;   D-pad   move            A / B          next / previous character here
;   Start   next sector     Select         previous sector

SAVE    = $6000
TEXT    = $2100                 ; nametable address of text row 0 (screen row 8)
OAM     = $0200

.segment "HEADER"
    .byte "NES", $1A, 2, 1      ; 32 KB program, 8 KB pictures
    .byte $12, $00, 1           ; mapper 1, battery; one 8 KB unit of RAM

.segment "ZEROPAGE"
ptr:    .res 2                  ; the byte under the cursor, in SAVE
sector: .res 1
col:    .res 1
row:    .res 1
pad:    .res 1                  ; held now
new:    .res 1                  ; acts this frame: just pressed, or repeating
hold:   .res 1                  ; frames until a held button repeats
frame:  .res 1
tmp:    .res 1

.segment "CODE"

.macro ppuaddr address
    lda #>(address)
    sta $2006
    lda #<(address)
    sta $2006
.endmacro

reset:
    sei
    cld
    ldx #$FF
    txs
    inx
    stx $2000                   ; no NMI, no picture yet
    stx $2001
    stx $4010
    lda #$40
    sta $4017
    lda #$80                    ; MMC1: clear its shift register
    sta $8000
    ldx #0
    lda #%01110                 ; vertical mirroring, last bank fixed at $C000, 8 KB CHR
    jsr mmc1_control
    lda #0                      ; bank 0 at $8000, RAM enabled
    ldy #5
:   sta $E000
    lsr a
    dey
    bne :-
    bit $2002
:   bit $2002
    bpl :-
    lda #0
    tax
:   sta $00,x                   ; SAVE is left alone: it is somebody's data
    sta OAM,x
    inx
    bne :-
    lda #$F8                    ; every sprite off the bottom
:   sta OAM,x
    inx
    bne :-
:   bit $2002
    bpl :-

    ppuaddr $3F00
    ldx #0
:   lda palette,x
    sta $2007
    inx
    cpx #32
    bne :-
    lda #20
    sta hold
    jsr draw_all

main:
    lda frame
:   cmp frame
    beq :-
    jsr read_pad
    jsr act
    jmp main

mmc1_control:
    ldy #5
:   sta $8000
    lsr a
    dey
    bne :-
    rts

nmi:
    pha
    inc frame
    pla
    rti

; ---- input

read_pad:
    lda pad
    sta tmp                     ; what was held last frame
    lda #1
    sta $4016
    lsr a
    sta $4016
    ldx #8
:   lda $4016
    and #3
    cmp #1
    rol pad                     ; A B Select Start Up Down Left Right
    dex
    bne :-
    lda pad
    cmp tmp
    beq @same
    lda #20
    sta hold
    lda tmp
    eor #$FF
    and pad
    sta new
    rts
@same:
    ldx #0
    stx new
    dec hold
    bne :+
    ldx #4
    stx hold
    sta new
:   rts

act:
    lda new
    beq @done
    and #%00110000
    bne @page
    lda new
    lsr a
    bcs @right
    lsr a
    bcs @left
    lsr a
    bcs @down
    lsr a
    bcs @up
    ldy #0
    lda new
    bmi @next
    lda (ptr),y                 ; B: previous character, ' ' to '~' only
    cmp #$21
    bcc :+
    cmp #$7F
    bcs :+
    sbc #0                      ; carry is clear, so this takes 1
    bne @store
:   lda #$7E
    bne @store
@next:
    lda (ptr),y                 ; A: next character
    cmp #$20
    bcc :+
    cmp #$7E
    bcs :+
    adc #1
    bne @store
:   lda #$20
@store:
    sta (ptr),y
    jmp draw_one
@right:
    inc col
    bne @moved
@left:
    dec col
@moved:
    lda col
    and #31
    sta col
    jmp draw_cursor
@down:
    inc row
    bne @moved_row
@up:
    dec row
@moved_row:
    lda row
    and #15
    sta row
    jmp draw_cursor
@page:
    and #%00010000              ; Start
    bne :+
    dec sector
    dec sector
:   inc sector
    lda sector
    and #15
    sta sector
    jmp draw_all
@done:
    rts

; ---- drawing. Each of these is called just after a vertical blank starts.

draw_all:
    lda #0
    sta $2000
    sta $2001                   ; picture off while the screen is rewritten
    bit $2002
    ppuaddr $2000
    lda #0
    tax
    ldy #4
:   sta $2007
    inx
    bne :-
    dey
    bne :-
    ppuaddr $2082
    ldx #0
:   lda title,x
    beq :+
    sta $2007
    inx
    bne :-
:   ppuaddr $20C2
    ldx #0
:   lda labels,x
    beq :+
    sta $2007
    inx
    bne :-
:   ppuaddr $2322
    ldx #0
:   lda help,x
    beq :+
    sta $2007
    inx
    bne :-
:   ppuaddr $2342
    ldx #0
:   lda help2,x
    beq :+
    sta $2007
    inx
    bne :-
:   ppuaddr TEXT
    lda #0
    sta ptr
    lda sector
    asl a
    adc #>SAVE
    sta ptr+1
    ldy #0
    ldx #2
:   lda (ptr),y
    jsr tile_for
    sta $2007
    iny
    bne :-
    inc ptr+1
    dex
    bne :-
    jsr set_ptr
    jsr draw_status
    bit $2002
:   bit $2002
    bpl :-
    jsr place_cursor
    lda #%10000000              ; NMI on
    sta $2000
    lda #%00011110              ; background and sprites on
    sta $2001
    rts

draw_one:
    jsr set_ptr
    lda row                     ; TEXT + row * 32 + col
    lsr a
    lsr a
    lsr a
    ora #>TEXT
    sta $2006
    lda row
    asl a
    asl a
    asl a
    asl a
    asl a
    ora col
    sta $2006
    ldy #0
    lda (ptr),y
    jsr tile_for
    sta $2007
draw_cursor:
    jsr set_ptr
    jsr draw_status
place_cursor:
    lda row                     ; sprites are drawn one line lower than their Y
    asl a
    asl a
    asl a
    adc #63
    sta OAM
    lda #2
    sta OAM+1
    lda #0
    sta OAM+2
    lda col
    asl a
    asl a
    asl a
    sta OAM+3
    lda #0
    sta $2003
    lda #>OAM
    sta $4014
    lda #0
    sta $2005
    sta $2005
    lda #%10000000
    sta $2000
    rts

set_ptr:                        ; ptr = SAVE + sector * 512 + row * 32 + col
    lda row
    asl a
    asl a
    asl a
    asl a
    asl a
    ora col
    sta ptr
    lda row
    lsr a
    lsr a
    lsr a
    sta ptr+1
    lda sector
    asl a
    ora ptr+1
    ora #>SAVE
    sta ptr+1
    rts

draw_status:                    ; sector, address and value, in hex
    ppuaddr $20C9
    lda sector
    jsr hex_low
    ppuaddr $20D2
    lda ptr+1
    sec
    sbc #>SAVE
    jsr hex
    lda ptr
    jsr hex
    ppuaddr $20DC
    ldy #0
    lda (ptr),y
hex:
    pha
    lsr a
    lsr a
    lsr a
    lsr a
    jsr hex_low
    pla
hex_low:
    and #15
    tax
    lda digits,x
    sta $2007
    rts

tile_for:                       ; ASCII is its own tile; 0 is blank, the rest a dot
    cmp #0
    beq :++
    cmp #$20
    bcc :+
    cmp #$7F
    bcc :++
:   lda #1
:   rts

.segment "RODATA"
palette:
    .byte $0F,$30,$30,$30, $0F,$30,$30,$30, $0F,$30,$30,$30, $0F,$30,$30,$30
    .byte $0F,$2A,$2A,$2A, $0F,$2A,$2A,$2A, $0F,$2A,$2A,$2A, $0F,$2A,$2A,$2A
digits: .byte "0123456789ABCDEF"
title:  .byte "8 KB OF BATTERY RAM", 0
labels: .byte "SECTOR    BYTE $      HEX", 0
help:   .byte "D-PAD MOVE    A B CHANGE", 0
help2:  .byte "START SELECT  SECTOR", 0

.segment "VECTORS"
    .word nmi, reset, nmi

.segment "CHARS"
    .incbin "editor.chr"
