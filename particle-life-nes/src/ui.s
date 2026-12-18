; Controller, table editor overlay, HUD.
;
;   Select          toggle the 4x4 table overlay
;   D-pad           overlay shown: move the cursor
;                   overlay hidden: Up/Down = more/fewer particles (16/32/48/64)
;   A / B           overlay shown: raise / lower the cell under the cursor
;   Start           randomize the table
;   Start+Select    respawn the particles
;   B+Select        next preset (hold B, tap Select)
;
; All VRAM changes go through the queue and are written by the NMI.

read_pad:
        lda pad
        sta pad_prev
        lda #1
        sta JOY1
        lsr a
        sta JOY1
        ldx #8
@l:     lda JOY1
        and #$03                ; bit 1 = Famicom expansion pad
        cmp #1
        rol pad
        dex
        bne @l
        lda pad_prev
        eor #$FF
        and pad
        sta pad_new
        rts

; Queue one tile: address in vq_addr, tile in A. Preserves X and Y.
vq_push:
        sty tmp2
        ldy vq_count
        cpy #VQ_MAX*3
        bcs @full
        sta vq+2,y
        lda vq_addr+1
        sta vq,y
        lda vq_addr
        sta vq+1,y
        iny
        iny
        iny
        sty vq_count
@full:  ldy tmp2
        rts

; Set table cell X to level A (0..6) and update the force pointers.
set_level:
        sta levels,x
        asl a
        asl a
        clc
        adc #>force_tables
        sta fhi,x
        adc #2
        ldy tr_tab,x
        sta fhj,y
        rts

; Queue the two tiles (sign, digit) of table cell X. Preserves X.
draw_cell:
        lda cell_addr_lo,x
        sta vq_addr
        lda cell_addr_hi,x
        sta vq_addr+1
        ldy levels,x
        lda sign_tile,y
        jsr vq_push
        inc vq_addr
        lda digit_tile,y
        jmp vq_push

; Queue the cursor underline (A = tile) below the current cell.
draw_cursor:
        pha
        lda cur_y
        asl a
        asl a
        ora cur_x
        tax
        lda cell_addr_lo,x
        clc
        adc #32
        sta vq_addr
        lda cell_addr_hi,x
        adc #0
        sta vq_addr+1
        pla
        jsr vq_push
        inc vq_addr
        jmp vq_push

load_preset:
        lda preset_idx
        asl a
        asl a
        asl a
        asl a
        sta tmp
        ldx #0
@l:     stx tmp2
        txa
        ora tmp
        tay
        lda presets,y
        jsr set_level
        ldx tmp2
        inx
        cpx #16
        bne @l
        lda #0
        sta redraw_idx
        rts

randomize:
        lda seed                ; stir in the time of the key press
        eor nmi_count
        bne :+
        lda #$5A
:       sta seed
        ldx #0
@l:     stx tmp
@r:     jsr rng
        and #7
        cmp #7
        beq @r
        ldx tmp
        jsr set_level
        ldx tmp
        inx
        cpx #16
        bne @l
        lda #0
        sta redraw_idx
        rts

; Set particle count from `mode`, recompute block ends, respawn.
set_mode:
        ldx mode
        lda mode_nparts,x
        sta nparts
        lda mode_apply,x
        sta apply_need
        lda mode_rotstep,x
        sta rot_step
        lda nparts
        lsr a
        lsr a
        sta blk_size
        ldx #0
        txa
@b:     sta blk_start,x
        clc
        adc blk_size
        sta blk_end,x
        inx
        cpx #4
        bne @b
        ; scheduler tables for this mode
        lda mode
        asl a
        asl a
        asl a
        asl a
        asl a
        tay
        ldx #0
@t:     lda need_tab,y
        sta need_ram,x
        lda base_tab,y
        sta base_ram,x
        lda frac_tab,y
        sta frac_ram,x
        iny
        inx
        cpx #17
        bne @t
        ; species palette per particle
        ldx #0
        ldy #0
@p:     txa
        cmp blk_end,y
        bcc :+
        iny
:       tya
        sta pattr,x
        inx
        cpx nparts
        bne @p
        ; HUD: N=nn
        lda #<HUD_N_ADDR
        sta vq_addr
        lda #>HUD_N_ADDR
        sta vq_addr+1
        lda nparts
        jsr draw_2digits
        ; fall through

; Scatter the particles with the LFSR, zero velocities, restart the pass.
respawn:
        jsr clear_oam
        ldx #0
@s:     jsr rng
        sta xs_hi,x
        jsr rng
        sta ys_hi,x
        lda #0
        sta xs_lo,x
        sta ys_lo,x
        sta vx_hi,x
        sta vx_lo,x
        sta vy_hi,x
        sta vy_lo,x
        sta ax_hi,x
        sta ay_hi,x
        lda #4
        sta ax_lo,x
        sta ay_lo,x
        inx
        cpx nparts
        bne @s
        jsr pass_reset
        lda #0
        sta rot
        sta parity
        lda #1
        sta ui_heavy
        rts

; Queue A (0..99) as two decimal digits at vq_addr.
draw_2digits:
        ldx #0
@d:     cmp #10
        bcc @o
        sbc #10
        inx
        bne @d
@o:     pha
        txa
        clc
        adc #TILE_D0
        jsr vq_push
        inc vq_addr
        pla
        clc
        adc #TILE_D0
        jmp vq_push

; Once per 60 frames: publish how many force passes completed = physics Hz.
hud_update:
        lda nmi_count
        sec
        sbc hz_t0
        cmp #60
        bcc @no
        lda hz_t0
        clc
        adc #60
        sta hz_t0
        lda pass_ctr
        sta hz
        lda #0
        sta pass_ctr
        lda #<HUD_HZ_ADDR
        sta vq_addr
        lda #>HUD_HZ_ADDR
        sta vq_addr+1
        lda hz
        jmp draw_2digits
@no:    rts

ui_update:
        lda #0
        sta ui_heavy
        lda ui_busy             ; remember last tick's flag in bit 1
        asl a
        and #2
        sta ui_busy
        lda pad_new
        bne :+
        lda redraw_idx
        cmp #16
        bcs :++
:       inc ui_busy
:
        lda pad_new
        and #BTN_SELECT
        beq @nosel
        lda pad
        and #BTN_START
        bne @respawn
        lda pad
        and #BTN_B
        beq @toggle
        ; B + Select: next preset
        ldx preset_idx
        inx
        cpx #NPRESETS
        bcc :+
        ldx #0
:       stx preset_idx
        jsr load_preset
        inc ui_heavy
        jmp @edit
@respawn:
        jsr respawn
        jmp @edit
@toggle:
        lda overlay_on
        eor #1
        sta overlay_on
        jsr copy_overlay_pal
        jmp @edit
@nosel:
        lda pad_new
        and #BTN_START
        beq @edit
        lda pad
        and #BTN_SELECT
        bne @respawn
        jsr randomize
        inc ui_heavy

@edit:
        lda overlay_on
        bne @overlay
        ; ---- overlay hidden: Up/Down change the particle count ----
        lda pad_new
        and #BTN_UP
        beq :+
        lda mode
        cmp #3
        bcs :+
        inc mode
        jsr set_mode
        jmp @redraw             ; one respawn per tick is all a frame has room for
:       lda pad_new
        and #BTN_DOWN
        beq :+
        lda mode
        beq :+
        dec mode
        jsr set_mode
:       jmp @redraw

@overlay:
        lda pad_new
        and #(BTN_UP | BTN_DOWN | BTN_LEFT | BTN_RIGHT)
        beq @nomove
        lda #TILE_BLANK
        jsr draw_cursor
        lda pad_new
        and #BTN_UP
        beq :+
        dec cur_y
:       lda pad_new
        and #BTN_DOWN
        beq :+
        inc cur_y
:       lda pad_new
        and #BTN_LEFT
        beq :+
        dec cur_x
:       lda pad_new
        and #BTN_RIGHT
        beq :+
        inc cur_x
:       lda cur_x
        and #3
        sta cur_x
        lda cur_y
        and #3
        sta cur_y
        lda #TILE_UNDER
        jsr draw_cursor
@nomove:
        lda cur_y
        asl a
        asl a
        ora cur_x
        tax
        lda pad_new
        and #BTN_A
        beq @nob_a
        lda levels,x
        cmp #6
        bcs @nob_a
        adc #1
        jsr set_level
        jsr draw_cell
@nob_a:
        lda pad_new
        and #BTN_B
        beq @redraw
        lda pad
        and #BTN_SELECT
        bne @redraw
        lda levels,x
        beq @redraw
        sec
        sbc #1
        jsr set_level
        jsr draw_cell

@redraw:
        ; after a preset/randomize: repaint the table one cell per tick
        ldx redraw_idx
        cpx #16
        bcs @done
        jsr draw_cell
        inc redraw_idx
@done:  rts

copy_overlay_pal:
        ldx #11
        lda overlay_on
        beq @off
@on:    lda pal_overlay_on,x
        sta pal_buf,x
        dex
        bpl @on
        bmi @set
@off:   lda pal_overlay_off,x
        sta pal_buf,x
        dex
        bpl @off
@set:   lda #1
        sta pal_dirty
        rts
