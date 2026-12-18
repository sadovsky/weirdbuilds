; NMI: copy finished output to the PPU. Never touches simulation state.
;   OAM DMA (513-514 cycles), bg palette (when the overlay toggles),
;   the VRAM queue (at most 16 tiles), scroll reset.

nmi:
        pha
        txa
        pha
        tya
        pha
        inc nmi_count
        bne :+
        inc nmi_count+1
:       lda frame_ready
        bne @ready
        inc lag_count           ; main loop overran the frame: show the old one
        jmp @done
@ready:
        lda #0
        sta OAMADDR
        lda #>OAM
        sta OAMDMA

        lda pal_dirty
        beq @nopal
        lda #$3F
        sta PPUADDR
        lda #$04
        sta PPUADDR
        ldx #0
@pal:   lda pal_buf,x
        sta PPUDATA
        inx
        cpx #12
        bne @pal
        lda #0
        sta pal_dirty
@nopal:
        ldx #0
@vq:    cpx vq_count
        bcs @vqdone
        lda vq,x
        sta PPUADDR
        lda vq+1,x
        sta PPUADDR
        lda vq+2,x
        sta PPUDATA
        inx
        inx
        inx
        bne @vq
@vqdone:
        lda #0
        sta vq_count
        sta PPUADDR             ; palette/VRAM writes moved the address: reset it
        sta PPUADDR
        sta PPUSCROLL
        sta PPUSCROLL
        lda #%10000000
        sta PPUCTRL
        lda #0
        sta frame_ready
@done:
        pla
        tay
        pla
        tax
        pla
irq:
        rti
