; Force pass ("physics step"), time-sliced across ticks.
;
; A pass visits every pair (i, j), i < j, exactly once:
;
;     for a in 0..3:                    species block of i
;       for b in a..3:                  species block of j     <- "block pair"
;         for i in block a:                                    <- "segment"
;           for j in block b, j > i:
;               pair(i, j)
;
; Species is implicit in the index (block b = particles b*N/4 .. (b+1)*N/4-1),
; so the four force-table pages are selected once per block pair (10 times a
; pass), not per pair. When the last block pair is done, forces are applied to
; the velocities (do_apply) and the next pass starts.
;
; The pair loop itself lives in zero-page RAM (segment ZPCODE, copied at
; reset) so that its operands can be patched: x_i, y_i, the end index and the
; table pages become immediates / absolute addresses. That is worth about 9
; cycles per interacting pair over (zp),y pointers.
;
; Scheduling: the slice must end before vblank, and the result must not depend
; on wall-clock time (refsim.py has to reproduce it bit for bit). So the loop
; spends an abstract budget instead of watching the clock:
;   - before a segment of n pairs starts, need_ram[n] units must be left
;     (enough for all n pairs to interact), otherwise the tick ends here;
;   - base_ram[n] + frac_ram[n]/256 units are charged up front (overhead + n
;     culled pairs);
;   - each pair that turns out to interact costs one more unit (dec budget).
; One unit = (cost of an interacting pair) - (cost of a culled pair). The
; constants come from measurements, see tools/plconfig.py.

.segment "ZPCODE": zeropage

; X = j, carry clear on entry
pair_loop:
        lda ys_hi,x
op_yim = * + 1
        sbc #0                  ; (y_j - y_i + 64) mod 256: in the box if < 128
        bmi pair_next
        and #$78
        asl a                   ; by << 4, carry clear
        sta z:op_by
        lda xs_hi,x
op_xim = * + 1
        sbc #0
        bmi pair_next
pair_hit:
        lsr a
        lsr a
        lsr a
op_by = * + 1
        ora #0
        tay                     ; Y = by*16 + bx
        dec budget

        clc
op_fxi = * + 2
        lda $FF00,y             ; force on i, x
        adc aix
        sta aix
        bvs fix_xi
c1:     clc
op_fyi = * + 2
        lda $FF00,y
        adc aiy
        sta aiy
        bvs fix_yi
c2:     clc
op_fxj = * + 2
        lda $FF00,y             ; force on j (negated table)
        adc ax_lo,x
        sta ax_lo,x
        bvs fix_xj
c3:     clc
op_fyj = * + 2
        lda $FF00,y
        adc ay_lo,x
        sta ay_lo,x
        bvs fix_yj
pair_next:
        inx
op_jend = * + 1
        cpx #0
        bcc pair_loop
        jmp pair_done

; Accumulators are 16-bit but only the low byte is touched per pair: the value
; is hi*256 + signed(lo), and hi moves only on signed overflow (rare). After
; an overflowing add, N set means the true sum was > 127.
fix_xi: bmi :+
        dec aix+1
        bvs c1
:       inc aix+1
        bvs c1
fix_yi: bmi :+
        dec aiy+1
        bvs c2
:       inc aiy+1
        bvs c2
fix_xj: bmi :+
        dec ax_hi,x
        bvs c3
:       inc ax_hi,x
        bvs c3
fix_yj: bmi :+
        dec ay_hi,x
        bvs pair_next
:       inc ay_hi,x
        bvs pair_next

.segment "CODE"

physics_slice:
        lda phase
        beq seg_loop
        jmp do_apply

slice_out:
        rts

seg_loop:
        lda bp_open
        bne seg_start
        ; ---- open block pair (a, b): patch the table pages and ranges ----
bp_setup:
        ldx bp                  ; a*4 + b
        ldy fhi,x               ; force on i (species a) from j (species b)
        sty op_fxi
        iny
        sty op_fyi
        ldy fhj,x               ; force on j from i, already negated
        sty op_fxj
        iny
        sty op_fyj
        ldy ph_b
        lda blk_end,y
        sta op_jend
        ldx ph_a
        lda blk_start,x
        sta ph_i
        cpx ph_b
        beq @same
        lda blk_start,y
        sta seg_j0              ; j always starts at the first particle of block b
        lda blk_end,x
        ldx #0
        beq @set
@same:  lda blk_end,x
        sec
        sbc #1                  ; the last particle of the block has no j > i
        ldx #1
@set:   sta iend
        stx same
        inc bp_open

seg_start:
        ldx ph_i
        lda same
        beq @diff
        inx
        stx seg_j0              ; same block: j starts at i+1
        dex
        clc
        lda op_jend
        sbc ph_i                ; n = jend - i - 1
        bcs @chk                ; always
@diff:  lda blk_size
@chk:   tay
        lda budget
        cmp need_ram,y
        bcs @ok
        lda reserve             ; top up from the reserve once per tick
        beq slice_out
        clc
        adc budget
        sta budget
        lda #0
        sta reserve
        lda budget
        cmp need_ram,y
        bcc slice_out
@ok:    lda frac                ; carry is set. The up-front charge has a
        sbc frac_ram,y          ; fractional part that is carried along:
        sta frac                ; a borrow here charges one more whole unit
        lda budget
        sbc base_ram,y
        sta budget
        lda ys_hi,x
        sec
        sbc #XOFF
        sta op_yim
        lda xs_hi,x
        sec
        sbc #XOFF
        sta op_xim
        lda ax_lo,x
        sta aix
        lda ax_hi,x
        sta aix+1
        lda ay_lo,x
        sta aiy
        lda ay_hi,x
        sta aiy+1
        ldx seg_j0
        clc
        jmp pair_loop

pair_done:
        ldx ph_i
        lda aix
        sta ax_lo,x
        lda aix+1
        sta ax_hi,x
        lda aiy
        sta ay_lo,x
        lda aiy+1
        sta ay_hi,x
        inx
        stx ph_i
        cpx iend
        bcs bp_close
        jmp seg_start
bp_close:
        lda #0
        sta bp_open
        inc bp
        inc ph_b
        lda ph_b
        cmp #4
        bcs :+
        jmp seg_loop
:       inc ph_a
        lda ph_a
        cmp #4
        bcs pass_end
        sta ph_b
        asl a
        asl a
        adc ph_a                ; carry clear: a*5 = index of (a, a)
        sta bp
        jmp seg_loop

apply_out:
        rts

pass_end:
        lda #1
        sta phase

; ---- end of pass: v += (acc - v + 4) >> 3, acc = 4 --------------------
; (friction v -= v/8 and force in one shift; the +4 rounds to nearest and is
; pre-loaded into the accumulator when it is cleared)
do_apply:
        lda applied             ; at most one pass end per tick
        bne apply_out
        lda budget
        cmp apply_need
        bcs @ok
        lda reserve
        beq apply_out
        clc
        adc budget
        sta budget
        lda #0
        sta reserve
        lda budget
        cmp apply_need
        bcc apply_out
@ok:    sbc apply_need
        sta budget

        ldx nparts
        dex
apply_loop:
        lda ax_lo,x
        bpl :+
        dec ax_hi,x             ; hi*256 + signed(lo) -> plain two's complement
:       sec
        sbc vx_lo,x
        tay
        lda ax_hi,x
        sbc vx_hi,x
        sta tmp
        lda shr3_tab,y
        ldy tmp
        ora shl5_tab,y
        clc
        adc vx_lo,x
        sta vx_lo,x
        lda asr3_tab,y
        adc vx_hi,x
        sta vx_hi,x

        lda ay_lo,x
        bpl :+
        dec ay_hi,x
:       sec
        sbc vy_lo,x
        tay
        lda ay_hi,x
        sbc vy_hi,x
        sta tmp
        lda shr3_tab,y
        ldy tmp
        ora shl5_tab,y
        clc
        adc vy_lo,x
        sta vy_lo,x
        lda asr3_tab,y
        adc vy_hi,x
        sta vy_hi,x

        lda #4
        sta ax_lo,x
        sta ay_lo,x
        lda #0
        sta ax_hi,x
        sta ay_hi,x
        dex
        bpl apply_loop
apply_done:
        inc applied
        inc pass_ctr
        inc pass_count
        bne :+
        inc pass_count+1
:       jsr pass_reset
        jmp seg_loop

; Restart the pair enumeration at block pair (0, 0).
pass_reset:
        lda #0
        sta phase
        sta ph_a
        sta ph_b
        sta bp
        sta bp_open
        rts
