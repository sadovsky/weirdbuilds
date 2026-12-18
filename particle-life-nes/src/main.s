; Particle Life NES - reset, init, main loop
; ca65 / ld65, NROM. One translation unit; the other files are included below.

.include "defs.inc"
.include "gen/chrmap.inc"
.include "gen/consts.inc"

.import __ZPCODE_LOAD__, __ZPCODE_RUN__, __ZPCODE_SIZE__

.segment "HEADER"
        .byte "NES", $1A
        .byte 2                 ; 2 x 16 KB PRG
        .byte 1                 ; 1 x 8 KB CHR
        .byte $00, $00          ; mapper 0, horizontal mirroring
        .res 8, 0

.segment "ZEROPAGE"
nmi_count:   .res 2     ; frames since reset (incremented in NMI)
tick_count:  .res 2     ; main-loop ticks since reset
pass_count:  .res 2     ; completed force passes ("physics steps")
lag_count:   .res 1     ; NMIs that found the main loop still busy
frame_ready: .res 1     ; main -> NMI handshake
pal_dirty:   .res 1
vq_count:    .res 1     ; bytes used in the VRAM queue
vq_addr:     .res 2
pad:         .res 1
pad_prev:    .res 1
pad_new:     .res 1
seed:        .res 2
mode:        .res 1     ; 0..3 -> 16/32/48/64 particles
nparts:      .res 1
blk_end:     .res 4     ; exclusive end index of each species block
rot:         .res 1     ; OAM rotation start particle
rot_step:    .res 1
parity:      .res 1
tmp_end:     .res 1
budget:      .res 1     ; scheduler units left this tick
reserve:     .res 1     ; ...plus this (lets the budget exceed 255)
frac:        .res 1     ; fractional units already paid for
apply_need:  .res 1
applied:     .res 1     ; a pass already ended this tick
phase:       .res 1     ; 0 = pairs, 1 = waiting to apply forces
ph_a:        .res 1     ; current block pair: species of i ...
ph_b:        .res 1     ; ... and of j
bp:          .res 1     ; ph_a*4 + ph_b
bp_open:     .res 1     ; block pair set up (operands patched)
same:        .res 1     ; ph_a == ph_b
ph_i:        .res 1     ; current segment (particle i)
iend:        .res 1
seg_j0:      .res 1
blk_start:   .res 4     ; first index of each species block
blk_size:    .res 1
aix:         .res 2     ; accumulators of particle i during its segment
aiy:         .res 2
tmp:         .res 1
tmp2:        .res 1
pass_ctr:    .res 1     ; passes in the current 60-frame window
hz_t0:       .res 1
hz:          .res 1     ; passes per 60 frames = physics Hz (NTSC)
overlay_on:  .res 1
cur_x:       .res 1     ; column = species being felt (b)
cur_y:       .res 1     ; row = species that feels (a)
redraw_idx:  .res 1     ; next table cell to redraw (16 = idle)
ui_heavy:    .res 1     ; this tick did a big UI job: skip integrate + physics
ui_busy:     .res 1     ; bit 0: UI work this tick, bit 1: last tick
preset_idx:  .res 1

.segment "CODE"

reset:
        sei
        cld
        ldx #$40
        stx JOY2FRAME           ; APU frame IRQ off
        ldx #$FF
        txs
        inx
        stx PPUCTRL
        stx PPUMASK
        stx $4010
        stx APUSTATUS
        bit PPUSTATUS
@vb1:   bit PPUSTATUS
        bpl @vb1
        txa                     ; A = 0
@clr:   sta $0000,x
        sta $0100,x
        sta $0300,x
        sta $0400,x
        sta $0500,x
        sta $0600,x
        sta $0700,x
        inx
        bne @clr
@vb2:   bit PPUSTATUS
        bpl @vb2

        ldx #0                  ; the pair loop runs from zero-page RAM
@zc:    lda __ZPCODE_LOAD__,x
        sta <__ZPCODE_RUN__,x
        inx
        cpx #<__ZPCODE_SIZE__
        bne @zc

        ; palettes
        lda #$3F
        sta PPUADDR
        lda #$00
        sta PPUADDR
        ldx #0
@pal:   lda pal_init,x
        sta PPUDATA
        inx
        cpx #32
        bne @pal

        ; nametable + attributes (1024 bytes)
        lda #$20
        sta PPUADDR
        lda #$00
        sta PPUADDR
        lda #<nametable_data
        sta vq_addr
        lda #>nametable_data
        sta vq_addr+1
        ldx #4
        ldy #0
@nt:    lda (vq_addr),y
        sta PPUDATA
        iny
        bne @nt
        inc vq_addr+1
        dex
        bne @nt

        lda #<SEED
        sta seed
        lda #>SEED
        sta seed+1
        lda #0
        sta preset_idx
        jsr load_preset
        lda #DEFAULT_MODE
        sta mode
        jsr set_mode            ; also spawns the particles

        lda #%00011110          ; show bg + sprites, no left-column clipping
        sta PPUMASK
        lda #1
        sta frame_ready
        bit PPUSTATUS           ; clear a stale vblank flag: the first NMI must
                                ; come at the start of a vblank, not late in one
        lda #%10000000          ; NMI on, bg + sprites from pattern table 0
        sta PPUCTRL

; ---- main loop: one iteration = one tick ------------------------------
; Everything that changes simulation state happens here, in a fixed order,
; so the state after T ticks is a pure function of (seed, inputs). The NMI
; only copies finished output to the PPU.
main_tick:
        lda #1
        sta frame_ready
@wait:  lda frame_ready
        bne @wait
tick_start:
        inc tick_count
        bne :+
        inc tick_count+1
:
@park:  lda tick_count          ; test hook, see defs.inc
        cmp dbg_stop
        bne @go
        lda tick_count+1
        cmp dbg_stop+1
        beq @park
@go:
        jsr read_pad
        jsr ui_update
        jsr hud_update
        lda ui_heavy
        bne tick_end            ; respawn etc. used up the frame
tick_render:
        jsr integrate_render
tick_phys:
        ldx mode
        ldy mode_reserve,x
        sty reserve
        lda mode_budget,x
        ldy ui_busy
        beq :+
        sec
        sbc #UI_UNITS           ; UI work and the VRAM queue it fills cost time
:       sta budget
        lda #0
        sta applied
        lda dbg_nophys          ; test hook: draw only
        bne tick_end
        jsr physics_slice
tick_end:
        jmp main_tick

; 16-bit Galois LFSR stepped 8 times, returns a fresh byte in A. Preserves X, Y.
; Unrolled: respawning 64 particles calls this 128 times inside one frame.
rng:
        lda seed
.repeat 8
        .scope
        asl a
        rol seed+1
        bcc skip
        eor #$39
skip:
        .endscope
.endrepeat
        sta seed
        rts

.include "nmi.s"
.include "physics.s"
.include "render.s"
.include "ui.s"
.include "tables.s"

.segment "VECTORS"
        .word nmi
        .word reset
        .word irq

.segment "CHARS"
        .incbin "chr/particle.chr"
