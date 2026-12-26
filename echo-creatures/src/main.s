; Echo creatures, main CPU side (65816). LoROM, FastROM, 32 KB.
;
; Main loop: take a row of 256 bytes from the sound CPU, look up a colour for
; each, turn them into one line of 4 bitplane pixels, queue it, read the pad.
; NMI: copy queued lines to video memory and scroll.

INIDISP = $2100
BGMODE  = $2105
BG1SC   = $2107
BG3SC   = $2109
BG12NBA = $210B
BG34NBA = $210C
BG1VOFS = $210E
BG3VOFS = $2112
VMAIN   = $2115
VMADD   = $2116
VMDATA  = $2118
CGADD   = $2121
CGDATA  = $2122
TM      = $212C
APU0    = $2140
APU1    = $2141
APU2    = $2142
APU3    = $2143
NMITIMEN = $4200
MEMSEL  = $420D
MDMAEN  = $420B
HVBJOY  = $4212
JOY1    = $4218
DMAP    = $4300
A1T     = $4302
A1B     = $4304
DAS     = $4305

; video memory, in words: $0000 the picture, one 256x256 4bpp bitmap
VCHR    = $4000                 ; letters and bars, 2bpp
VMAP3   = $5000
VMAP1   = $5400

; direct page
tmp     = $00
ptr     = $02
par     = $10                   ; the 16 settings, same order as in spc.s
p_efb   = $18
p_lean  = $19
p_view  = $1A
p_vol   = $1B
p_spark = $1C
p_hush  = $1D
joy     = $20                   ; held
joyold  = $22
hit     = $24                   ; pressed since last looked at
frames  = $26
seen    = $28                   ; frames at the last look
rep     = $2A                   ; frames until up/down repeats
qhead   = $2C                   ; lines made (8 bit counters)
qtail   = $2D                   ; lines shown
vline   = $2E                   ; next line of the bitmap to write
dirty   = $30                   ; 1: status lines want copying
newpal  = $31
cursor  = $32                   ; 0-7 taps, 8 feedback, 9 lean
species = $33
loud    = $34                   ; this rule's volume
mute    = $35
kind    = $36                   ; 0 species, 1 edited, 2 random
rng     = $38
rownum  = $3A                   ; from the sound CPU, for the tests
skips   = $3B
pal     = $3C
acc     = $3E
lines   = $40                   ; 16 bit count of lines made, for the tests

levels  = $0200                 ; 258: colour * 2 of each pixel of a row
level   = $0400                 ; 256: sample byte -> colour * 2
line    = $0600                 ; 128: a line of tiles
queue   = $0800                 ; 8 lines
hud     = $0C00                 ; tilemap rows 0-27

SPSIZE  = 32                    ; bytes per entry in the species table

        .org $8000
        .a8
        .i8
reset:  sei
        clc
        xce
        jml $800000+@fast
@fast:  rep #$38
        .a16
        .i16
        ldx #$1FFF
        txs
        lda #0
        tcd
        sep #$20
        .a8
        lda #$80
        pha
        plb
        lda #1
        sta MEMSEL
        lda #$80
        sta INIDISP
        stz.w NMITIMEN
        ldx #0                  ; clear the video registers, twice for the
@regs:  stz $2101,x             ; ones that take two writes
        stz $2101,x
        inx
        cpx #$33
        bne @regs
        lda #$80
        sta VMAIN
        ldx #0                  ; clear low RAM
        rep #$20
        .a16
@ram:   stz $0000,x
        inx
        inx
        cpx #$1F00
        bne @ram
        lda #0
        sta VMADD               ; clear video memory
        ldx #$8000
@vram:  stz VMDATA
        dex
        bne @vram
        sep #$20
        .a8

        jsr upload              ; start the sound CPU; it needs 0.4 s to settle

        ldx #VCHR               ; letters and bars
        stx VMADD
        ldx #0
@chr:   lda chars,x
        sta VMDATA
        inx
        lda chars,x
        sta VMDATA+1
        inx
        cpx #len_chars
        bne @chr
        ldx #VMAP1              ; the picture: tiles 0-1023 in order, palette 2
        stx VMADD
        rep #$20
        .a16
        lda #$0800
@map:   sta VMDATA
        inc a
        cmp #$0C00
        bne @map
        sep #$20
        .a8
        stz CGADD
        ldx #0
@pal:   lda textpal,x
        sta CGDATA
        inx
        cpx #32
        bne @pal

        ldx #0                  ; status area: opaque in the top 5 rows and the
@h1:    lda #$20                ; help line, see-through elsewhere
        sta hud+1,x
        lda #BLANK
        cpx #320
        bcc @h2
        cpx #27*64
        bcs @h2
        lda #CLEAR
@h2:    sta hud,x
        inx
        inx
        cpx #1792
        bne @h1
        ldx #0
        ldy #0
@help:  lda helptext,y
        sec
        sbc #32
        sta hud+26*64,x
        lda #$28                ; palette 2, in front
        sta hud+26*64+1,x
        inx
        inx
        iny
        cpy #32
        bne @help
        ldx #0
@bcol:  lda #$2C                ; bars: palette 3
        sta hud+3*64+1,x
        inx
        inx
        cpx #128
        bne @bcol

        ldx #VMAP3
        stx VMADD
        ldx #0
@hudv:  ldy hud,x
        sty VMDATA
        inx
        inx
        cpx #1792
        bne @hudv

        lda #$09                ; mode 1, BG3 in front
        sta BGMODE
        lda #>VMAP1
        sta BG1SC
        lda #>VMAP3
        sta BG3SC
        stz BG12NBA
        lda #$FF                ; tile row n on screen lines 8n to 8n+7
        sta BG3VOFS
        sta BG3VOFS
        lda #$04
        sta BG34NBA
        lda #$05
        sta TM

        rep #$20
        .a16
        lda #$ACE1
        sta rng
        lda #176                ; the first line lands at the bottom of the screen
        sta vline
        sep #$20
        .a8
        lda #0
        jsr load
        jsr status
@vb:    lda HVBJOY
        bpl @vb
        lda #$0F
        sta INIDISP
        lda #$81
        sta NMITIMEN

; --------------------------------------------------------------------------
main:   jsr getrow
        jsr makeline
        jsr input
        lda dirty
        beq main
        cmp #2                  ; 2: rebuild, then 1: ready to copy
        bne main
        jsr status
        bra main

; ----------------- a row from the sound CPU, settings back on the way
getrow: sep #$30
        .a8
        .i8
@head:  lda APU0
        cmp #1
        bne @head
        lda APU1
        sta rownum
        lda APU2
        sta skips
        lda par
        sta APU1
        lda #1
        sta APU0
        .rept 86, i
@w{i}:  lda APU0
        cmp #{i+2}
        bne @w{i}
        ldx APU1
        ldy APU2
        lda APU3
        sta tmp
        .if {i} < 15
        lda par+{i}+1
        sta APU1
        .endif
        lda #{i+2}
        sta APU0
        lda level,x
        sta levels+{i}*3
        lda level,y
        sta levels+{i}*3+1
        ldx tmp
        lda level,x
        sta levels+{i}*3+2
        .endr
        rep #$10
        .i16
        rts

; ------------------- 256 colours -> 32 tiles' worth of one line, 4 bitplanes
makeline:
        lda qhead               ; no room: drop it
        sec
        sbc qtail
        cmp #8
        bcc @room
        rts
@room:  rep #$20
        .a16
        sep #$10
        .i8
        .rept 32, t
        ldx levels+{t*8}
        lda planes01,x
        .rept 7, p
        asl a
        ldx levels+{t}*8+{p+1}
        ora planes01,x
        .endr
        sta line+{t*4}
        ldx levels+{t*8}
        lda planes23,x
        .rept 7, p
        asl a
        ldx levels+{t}*8+{p+1}
        ora planes23,x
        .endr
        sta line+{t*4+2}
        .endr
        rep #$10
        .i16
        lda qhead               ; copy to its place in the queue
        and #7
        xba
        lsr a                   ; * 128
        clc
        adc #queue
        tay
        ldx #line
        lda #127
        phb
        mvn $00,$00
        plb
        inc lines
        sep #$20
        .a8
        inc qhead
        rts

; --------------------------------------------------------------------------
nmi:    rep #$30
        .a16
        .i16
        pha
        phx
        phy
        phb
        sep #$20
        .a8
        lda #$80
        pha
        plb
        lda $4210
        lda qtail               ; up to 3 lines a frame
        cmp qhead
        beq @lined
        jsr putline
        lda qtail
        cmp qhead
        beq @lined
        jsr putline
        lda qtail
        cmp qhead
        beq @lined
        jsr putline
@lined: lda vline               ; newest line sits just above the help line
        clc
        adc #47
        sta BG1VOFS
        stz BG1VOFS

        lda dirty
        cmp #1
        bne @nohud
        stz dirty
        lda #$80
        sta VMAIN
        ldx #VMAP3
        stx VMADD
        ldx #hud
        ldy #320
        jsr dma
@nohud: lda newpal
        beq @nopal
        stz newpal
        lda #33
        sta CGADD
        ldx pal
        ldy #15
@pal:   lda palettes,x
        sta CGDATA
        lda palettes+1,x
        sta CGDATA
        inx
        inx
        dey
        bne @pal
@nopal:
@joyw:  lda HVBJOY
        lsr a
        bcs @joyw
        rep #$20
        .a16
        inc frames
        lda joy
        sta joyold
        lda JOY1
        bit #$000F              ; not a pad
        beq @pad
        lda #0
@pad:   sta joy
        lda joyold
        eor #$FFFF
        and joy
        ora hit
        sta hit
        plb
        ply
        plx
        pla
        rti

        .a8
putline:
        lda #$88                ; address bits rotated, so that a line of 32
        sta VMAIN               ; 4bpp tiles is 64 words in a row
        rep #$20
        .a16
        lda vline
        and #$00FF
        xba
        lsr a
        lsr a
        sta VMADD
        lda qtail
        and #7
        xba
        lsr a
        clc
        adc #queue
        tax
        sep #$20
        .a8
        ldy #128
        jsr dma
        inc vline
        inc qtail
        rts

dma:    stx A1T
        sty DAS
        stz A1B
        ldx #$1801              ; two registers, to $2118
        stx DMAP
        lda #1
        sta MDMAEN
        rts

; -------------------------------------------------------------------- the pad
input:  rep #$20
        .a16
        lda frames
        cmp seen
        bne @new
        sep #$20
        .a8
        rts
        .a16
@new:   sta seen
        lda rng                 ; keep the dice rolling
        lsr a
        bcc @r
        eor #$B400
@r:     sta rng
        sep #$20
        .a8
        ldx hit
        stz hit
        stz hit+1
        stx tmp
        lda tmp+1               ; B Y Select Start Up Down Left Right
        bit #$80
        beq @notb
        inc p_hush
@notb:  bit #$40
        beq @noty
        lda p_view
        eor #2
        sta p_view
        jsr redraw
        lda tmp+1
@noty:  bit #$20
        beq @nosel
        lda p_view
        eor #1
        sta p_view
        jsr redraw
        lda tmp+1
@nosel: bit #$10
        beq @nost
        lda mute
        eor #1
        sta mute
        jsr setvol
        lda tmp+1
@nost:  bit #$02
        beq @noleft
        lda cursor
        dec a
        bpl @cset
        lda #9
@cset:  sta cursor
        jsr redraw
        lda tmp+1
@noleft:
        bit #$01
        beq @noright
        lda cursor
        inc a
        cmp #10
        bcc @cset2
        lda #0
@cset2: sta cursor
        jsr redraw
@noright:
        lda tmp                 ; A X L R
        bpl @nota
        inc p_spark
@nota:  bit #$40
        beq @notx
        jsr random
        bra @updown
@notx:  bit #$20
        beq @notl
        lda species
        dec a
        bpl @load
        lda #SPECIES-1
@load:  jsr load
        bra @updown
@notl:  bit #$10
        beq @updown
        lda species
        inc a
        cmp #SPECIES
        bcc @load
        lda #0
        bra @load

@updown:
        lda tmp+1               ; a fresh press moves 1 and arms the repeat
        and #$0C
        beq @held
        ldx #18
        stx rep
        bra @move
@held:  lda joy+1
        and #$0C
        beq @end
        dec rep
        bne @end
        ldx #2
        stx rep
@move:  ldx cursor
        rep #$20
        .a16
        txa
        and #$00FF
        tax
        sep #$20
        .a8
        lda joy+1
        and #$08
        beq @down
        lda par,x
        cmp #$7F
        beq @end
        cpx #9
        bne @up1
        cmp #32
        beq @end
@up1:   inc par,x
        bra @moved
@down:  lda par,x
        cmp #$80
        beq @end
        cpx #9
        bne @dn1
        cmp #$E0
        beq @end
@dn1:   dec par,x
@moved: cpx #9
        beq @view
        lda #1
        sta kind
        lda loud                ; an edited rule is no louder than 12
        cmp #13
        bcc @quiet
        lda #12
        sta loud
        jsr setvol
@quiet: cpx #8
        bne @view
        jsr mklevel
@view:  jsr redraw
@end:   rts

redraw: lda #2
        sta dirty
        rts

setvol: lda mute
        beq @on
        stz p_vol
        rts
@on:    lda loud
        sta p_vol
        rts

; ------------------------------------------------ species A: settings, colours
load:   sta species
        rep #$20
        .a16
        and #$00FF
        asl a
        asl a
        asl a
        asl a
        asl a
        tax
        sep #$20
        .a8
        phx
        ldy #0
@copy:  lda spectab,x
        phx
        tyx
        sta par,x
        plx
        inx
        iny
        cpy #10
        bne @copy
        lda spectab,x
        sta loud
        lda spectab+1,x
        rep #$20
        .a16
        and #$00FF
        asl a
        asl a
        asl a
        asl a
        asl a
        sta pal
        sep #$20
        .a8
        plx
        inc newpal
        stz kind
grow:   jsr setvol              ; start again from one spark
        jsr mklevel
        inc p_hush
        inc p_spark
        jmp redraw

; ----------------------------------------------------------------- a random rule
; Taps 0 a b c d c b a: even around tap 4, so the pattern leans by 3. The newest
; tap a stays small. That is what makes a rule lively: see the README.
random: jsr rand8
        and #31
        sec
        sbc #16
        sta par+1
        sta par+7
        jsr rand8
        and #127
        sta par+2
        sta par+6
        jsr rand8
        and #127
        sta par+3
        sta par+5
        jsr rand8
        cmp #192
        bcs random
        sec
        sbc #64
        sta par+4
        stz par
        rep #$20                ; sum = a + 2b + 2c + d
        .a16
        lda par+2
        and #$00FF
        sta acc
        lda par+3
        and #$00FF
        clc
        adc acc
        asl a
        sta acc
        lda par+1
        jsr addacc
        lda par+4
        jsr addacc
        cmp #160
        sep #$20
        .a8
        bcc random
        lda acc+1               ; below zero
        bmi random
        lda acc+1               ; feedback = 1.05 to 1.13 times what overflows
        lsr a
        ror acc
        lsr a
        ror acc
        jsr rand8
        and #7
        rep #$20
        .a16
        and #$00FF
        asl a
        asl a
        asl a
        asl a
        asl a
        asl a
        clc
        adc #4300
        sta $4204
        sep #$20
        .a8
        lda acc
        sta $4206
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        lda $4214
        bpl @fits
        lda #127
@fits:  sta p_efb
        lda #3
        sta p_lean
        lda #12
        sta loud
        lda #2
        sta kind
        jmp grow

        .a16
addacc: and #$00FF              ; acc += sign extended byte
        cmp #$0080
        bcc @p
        ora #$FF00
@p:     clc
        adc acc
        sta acc
        rts
        .a8

rand8:  ldy #8
        rep #$20
        .a16
        lda rng
@b:     lsr a
        bcc @n
        eor #$B400
@n:     dey
        bne @b
        sta rng
        sep #$20
        .a8
        rts

; ------------------------------------------------------- sample byte -> colour
; Samples stay within +-|feedback|, so the 15 colours are spread over that:
; colour = 8 + round(7.5 * byte / |feedback|), held to 1..15, stored doubled.
mklevel:
        lda p_efb
        bpl @abs
        eor #$FF
        inc a
@abs:   cmp #0
        bne @nz
        inc a
@nz:    rep #$20
        .a16
        and #$00FF
        sta acc                 ; counts up by 15 a step, wraps at 2 |feedback|
        asl a
        sta ptr
        sep #$20
        .a8
        stz tmp                 ; colours away from the middle, doubled
        ldx #0
        ldy #255
@fill:  lda #16                 ; byte x and byte -1-x
        clc
        adc tmp
        sta level,x
        phx
        lda #16
        sec
        sbc tmp
        rep #$20
        .a16
        pha
        tya
        inc a
        and #$00FF
        tax
        pla
        sep #$20
        .a8
        cpx #0
        beq @skip               ; -0 is 0
        sta level,x
@skip:  plx
        rep #$20
        .a16
        lda acc
        clc
        adc #15
@more:  cmp ptr
        bcc @less
        sbc ptr
        pha
        lda tmp
        and #$00FF
        cmp #14
        bcs @cap
        sep #$20
        .a8
        inc tmp
        inc tmp
        rep #$20
        .a16
@cap:   pla
        bra @more
@less:  sta acc
        sep #$20
        .a8
        inx
        dey
        cpx #128
        bne @fill
        lda #16                 ; -128
        sec
        sbc tmp
        sta level+128
        rts

; ------------------------------------------------------------- the status lines
status: ldx #0                  ; row 1, blank and in the plain palette
@clr:   lda #BLANK
        sta hud+64,x
        lda #$20
        sta hud+65,x
        sta hud+129,x
        inx
        inx
        cpx #64
        bne @clr

        lda kind
        beq @named
        ldy #edited
        cmp #1
        beq @txt
        ldy #randomed
        bra @txt
@named: rep #$20
        .a16
        lda species
        and #$00FF
        asl a
        asl a
        asl a
        asl a
        asl a
        clc
        adc #spectab+16
        tay
        sep #$20
        .a8
@txt:   ldx #64
        lda #12
        jsr text
        ldy #t_fb
        ldx #64+22
        lda #2
        jsr text
        lda p_efb
        ldx #64+26
        jsr number
        ldy #t_lean
        ldx #64+36
        lda #4
        jsr text
        lda p_lean
        ldx #64+44
        jsr number
        lda p_view
        rep #$20
        .a16
        and #3
        asl a
        asl a
        asl a
        clc
        adc #views
        tay
        sep #$20
        .a8
        ldx #64+52
        lda #6
        jsr text

        ldy #0                  ; row 2: taps. rows 3 and 4: bars
@tap:   rep #$20
        .a16
        tya
        asl a
        asl a
        asl a
        tax
        sep #$20
        .a8
        lda par,y
        phy
        phx
        jsr bar
        plx
        rep #$20
        .a16
        txa
        clc
        adc #128
        tax
        sep #$20
        .a8
        ply
        lda par,y
        phy
        jsr number
        ply
        iny
        cpy #8
        bne @tap

        lda cursor              ; highlight
        cmp #8
        bcs @other
        rep #$20
        .a16
        and #7
        asl a
        asl a
        asl a
        clc
        adc #128
        tax
        sep #$20
        .a8
        ldy #4
        bra @hl
@other: ldx #64+22
        ldy #6
        cmp #8
        beq @hl
        ldx #64+36
        ldy #8
@hl:    lda #$24
        sta hud+1,x
        inx
        inx
        dey
        bne @hl
        lda #1
        sta dirty
        rts

text:   sta tmp                 ; A letters from Y to hud+X
@t:     lda $0000,y
        sec
        sbc #32
        sta hud,x
        inx
        inx
        iny
        dec tmp
        bne @t
        rts

number: pha                     ; signed, right aligned in 4
        lda #BLANK
        sta hud,x
        sta hud+2,x
        sta hud+4,x
        pla
        stz tmp
        cmp #$80
        bcc @plus
        inc tmp
        eor #$FF
        inc a
@plus:  ldy #0
@tens:  cmp #10
        bcc @ones
        sbc #10
        iny
        bra @tens
@ones:  clc
        adc #16
        sta hud+6,x
        tya
        beq @sign
        ldy #0
@tens2: cmp #10
        bcc @ones2
        sbc #10
        iny
        bra @tens2
@ones2: clc
        adc #16
        sta hud+4,x
        dex
        dex
        tya
        beq @sign
        clc
        adc #16
        sta hud+4,x
        dex
        dex
@sign:  lda tmp
        beq @done
        lda #13                 ; -
        sta hud+4,x
@done:  rts

bar:                            ; tap value A as a bar, in 3 columns of hud+X
        cmp #$80
        bcs @neg
        adc #8                  ; carry is clear
        lsr a
        lsr a
        lsr a
        lsr a
        clc
        adc #BARUP
        sta tmp
        lda #BARDOWN
        sta tmp+1
        bra @put
@neg:   eor #$FF
        clc
        adc #9
        lsr a
        lsr a
        lsr a
        lsr a
        clc
        adc #BARDOWN
        sta tmp+1
        lda #BARUP
        sta tmp
@put:   lda tmp
        sta hud+3*64+2,x
        sta hud+3*64+4,x
        sta hud+3*64+6,x
        lda tmp+1
        sta hud+4*64+2,x
        sta hud+4*64+4,x
        sta hud+4*64+6,x
        rts

; ---------------------------------------- hand the sound CPU its program (IPL)
upload: ldx #$BBAA
@rdy:   cpx APU0
        bne @rdy
        ldx #SPCORG
        stx APU2
        lda #1
        sta APU1
        lda #$CC
        sta APU0
@ack:   cmp APU0
        bne @ack
        ldx #0
@byte:  lda spccode,x
        sta APU1
        rep #$20
        .a16
        txa
        sep #$20
        .a8
        sta APU0
@echo:  cmp APU0
        bne @echo
        inx
        cpx #len_spc
        bne @byte
        ldy #SPCORG
        sty APU2
        stz APU1
        inc a
        inc a
        bne @nz
        inc a
@nz:    sta APU0
@run:   cmp APU0
        bne @run
        stz APU0
@up:    lda APU0                ; it clears this once it is in step with its DSP
        bne @up
        rts

; -------------------------------------------------------------------------- data
planes01:
        .rept 16, v
        .dw ({v} & 1) | ({v} & 2) << 7
        .endr
planes23:
        .rept 16, v
        .dw ({v} >> 2 & 1) | ({v} >> 2 & 2) << 7
        .endr
t_fb:   .db "FB"
t_lean: .db "LEAN"
edited: .db "EDITED      "
randomed: .db "RANDOM      "
views:  .db " L 2:1  ", " R 2:1  ", " L 1:1  ", " R 1:1  "
helptext: .db " A SPARK  B HUSH  X NEW  Y ZOOM "
spectab: .db SPECDATA
palettes: .db PALDATA
textpal: .db TEXTPAL
chars:  .db CHARDATA
spccode: .db SPCDATA

        .org $FFB0
        .db "01ECHO", 0,0,0,0,0,0,0,0,0,0
        .db "ECHO CREATURES       "
        .db $30, $00, $05, $00, $01, $33, $00
        .dw $FFFF, $0000        ; checksum, filled in by the build
        .dw 0, 0, 0, 0, 0, nmivec, 0, 0
        .dw 0, 0, 0, 0, 0, 0, reset, 0
        .org $FFA0
nmivec: jml $800000+nmi
