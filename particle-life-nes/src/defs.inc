; ---- hardware ----------------------------------------------------------
PPUCTRL   = $2000
PPUMASK   = $2001
PPUSTATUS = $2002
OAMADDR   = $2003
PPUSCROLL = $2005
PPUADDR   = $2006
PPUDATA   = $2007
OAMDMA    = $4014
APUSTATUS = $4015
JOY1      = $4016
JOY2FRAME = $4017

BTN_A      = $80
BTN_B      = $40
BTN_SELECT = $20
BTN_START  = $10
BTN_UP     = $08
BTN_DOWN   = $04
BTN_LEFT   = $02
BTN_RIGHT  = $01

; ---- RAM layout (struct of arrays, 64 entries each) ---------------------
OAM    = $0200          ; shadow, DMA'd in NMI

xs_hi  = $0300          ; 8.8 fixed position; the hi byte is the pixel
xs_lo  = $0340
ys_hi  = $0380
ys_lo  = $03C0

vx_hi  = $0400          ; 8.8 fixed velocity, px per tick
vx_lo  = $0440
vy_hi  = $0480
vy_lo  = $04C0

levels  = $0500         ; [16] attraction level 0..6 (= -3..+3), index a*4+b
fhi     = $0510         ; [16] hi byte of FXP page for force on a from b
fhj     = $0520         ; [16] hi byte of FXN page for force on b from a (transposed)
pal_buf = $0530         ; [12] bg palettes 1..3, copied to the PPU when pal_dirty
pattr   = $0540         ; [64] OAM attribute (species palette) per particle
need_ram = $0580        ; [17] scheduler tables for the current mode, index = pairs
base_ram = $05A0        ; [17]
frac_ram = $05C0        ; [17]
dbg_stop = $05F0        ; [2] test hook: main loop parks when tick_count == dbg_stop
dbg_nophys = $05F2      ; test hook: non-zero skips the force pass (sprites still drawn)

ax_lo  = $0600          ; force accumulators. value = hi*256 + signed(lo)
ax_hi  = $0640
ay_lo  = $0680
ay_hi  = $06C0

vq     = $0700          ; VRAM queue: (addr hi, addr lo, tile) x 16
VQ_MAX = 16
