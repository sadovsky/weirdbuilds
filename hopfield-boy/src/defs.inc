; ---------------------------------------------------------------- hardware
DEF rP1    EQU $FF00
DEF rDIV   EQU $FF04
DEF rIF    EQU $FF0F
DEF rNR52  EQU $FF26
DEF rLCDC  EQU $FF40
DEF rSTAT  EQU $FF41
DEF rSCY   EQU $FF42
DEF rSCX   EQU $FF43
DEF rLY    EQU $FF44
DEF rBGP   EQU $FF47
DEF rOBP0  EQU $FF48
DEF rVBK   EQU $FF4F
DEF rBCPS  EQU $FF68
DEF rBCPD  EQU $FF69
DEF rOCPS  EQU $FF6A
DEF rOCPD  EQU $FF6B
DEF rIE    EQU $FFFF

DEF PAD_A      EQU 0    ; bit numbers in hPad and hPress
DEF PAD_B      EQU 1
DEF PAD_SELECT EQU 2
DEF PAD_START  EQU 3
DEF PAD_RIGHT  EQU 4
DEF PAD_LEFT   EQU 5
DEF PAD_UP     EQU 6
DEF PAD_DOWN   EQU 7

DEF LCDC_PLAY  EQU $93  ; screen, background and sprites on, tiles at $8000
DEF LCDC_TITLE EQU $99  ; the same with map $9C00 and no sprites

DEF N          EQU 144  ; neurons
DEF SPRITES    EQU 12
DEF PLOT_MAX   EQU 143  ; last column of the energy plot
DEF FLASH      EQU 4    ; how many of the last flips stay highlighted

DEF MODE_DRAW    EQU 0
DEF MODE_RECALL  EQU 1
DEF MODE_SETTLED EQU 2

; --------------------------------------------------------------------- RAM
; The network.  One byte per neuron and page, so that stepping H moves from a
; neuron's state to the two halves of its field.
;   field = threshold + the sum of the links from every neuron that is on
SECTION "Network", WRAM0[$C000]
wX::        ds N            ; 1 = on
            ds 256 - N
wFieldLo::  ds N
            ds 256 - N
wFieldHi::  ds N
            ds 256 - N
wBoard::    ds N            ; the tile each cell shows
            ds 256 - N
wTrace::    ds 256          ; neurons in the order they flipped in this recall
wColumn::   ds 48           ; the three plot tiles being drawn, 2 bytes a line
wBits::     ds 18           ; a drawing, one bit per cell
wStatus::   ds 12           ; tiles of the status line
SECTION "Stack", WRAM0[$DF00]
wStack::    ds $100
wStackTop::

SECTION "HRAM", HRAM
hVars::
hFrame::    db              ; set by VBlank
hClock::    db              ; free running frame counter
hWorstLY::  db              ; latest line at which a VBlank handler finished
hLCDC::     db
hColumnAt:: db              ; plot column in wColumn to copy, $FF = none
hMode::     db
hRuns::     db              ; recalls finished
hSteps::    db              ; flips in this recall (stays at 255)
hDigits::   ds 3            ; ... as tiles
hEnergy::   dw              ; energy of the network, signed
hOn::       db              ; neurons that are on
hBest::     db              ; the neuron that wants to flip most, $FF = none
hSpeed::    db              ; frames per flip
hFound::    db              ; sprite the network rests on, $FF = none
hX::        db              ; cursor
hY::        db
hRepeat::   db
hShow::     db              ; 1 = show the cursor
hPlotEnd::  db              ; plot tile columns in use
hMask::     db              ; bits of a plot tile to draw
hLast::     db              ; sprite smudged last
hSide::     db              ; half of the board copied last
hPad::      db              ; buttons held
hPress::    db              ; newly pressed buttons nobody has handled yet
hRng::      dw
hCGB::      db
hTmp::      db
hVarsEnd::
