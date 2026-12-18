; Integrate positions and fill the OAM shadow, every tick.
;
; Sprite-per-scanline limit: the PPU draws the first 8 sprites in OAM order on
; a line and drops the rest. Frames alternate between
;     forward:  OAM order = particle rot, rot+1, rot+2 ...
;     backward: OAM order = particle rot-1, rot-2, rot-3 ...
; so on a line with up to 16 particles every one is drawn at least every
; other frame (the forward frame shows the 8 after rot, the backward frame the
; 8 before it). rot then advances by a stride coprime with N, so lines with
; more than 16 are still covered over a few frames.

.macro PART_LOOP stepop
        .local @loop
@loop:  clc
        lda ys_lo,x
        adc vy_lo,x
        sta ys_lo,x
        lda ys_hi,x
        adc vy_hi,x
        sta ys_hi,x
        sta OAM,y               ; sprite Y (drawn one line lower; y >= 239 is off-screen)
        clc
        lda xs_lo,x
        adc vx_lo,x
        sta xs_lo,x
        lda xs_hi,x
        adc vx_hi,x
        sta xs_hi,x
        sta OAM+3,y
        lda pattr,x
        sta OAM+2,y
        stepop
        stepop
        stepop
        stepop
        inx
        cpx tmp_end
        bne @loop
        rts
.endmacro

fwd_loop:
        PART_LOOP iny
bwd_loop:
        PART_LOOP dey

integrate_render:
        lda parity
        eor #1
        sta parity
        bne @back
        ; forward frame: advance the rotation first
        lda rot
        clc
        adc rot_step
        cmp nparts
        bcc :+
        sbc nparts
:       sta rot
        ldy #0
        ldx rot
        lda nparts
        sta tmp_end
        jsr fwd_loop
        lda rot
        beq @done
        sta tmp_end
        ldx #0
        jsr fwd_loop
@done:  rts
@back:
        lda nparts
        asl a
        asl a
        sec
        sbc #4
        tay                     ; last used OAM slot
        ldx rot
        lda nparts
        sta tmp_end
        jsr bwd_loop
        lda rot
        beq @done
        sta tmp_end
        ldx #0
        jmp bwd_loop

; Hide all 64 sprites and set their tile.
clear_oam:
        ldx #0
@l:     lda #$F0
        sta OAM,x
        lda #TILE_DOT
        sta OAM+1,x
        lda #0
        sta OAM+2,x
        sta OAM+3,x
        inx
        inx
        inx
        inx
        bne @l
        rts
