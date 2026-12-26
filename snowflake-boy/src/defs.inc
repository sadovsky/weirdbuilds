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

DEF PAD_A      EQU $01
DEF PAD_B      EQU $02
DEF PAD_SELECT EQU $04
DEF PAD_START  EQU $08

; -------------------------------------------------------------------- cells
; One byte per cell, 64 x 64 cells at wCells, address = $C000 + row*64 + column.
;   bits 0-2  number of frozen neighbours
;   bits 6-7  colour: 0 water, 1 light ice, 2 white ice
DEF CENTRE     EQU $C000 + 32 * 64 + 32

; ------------------------------------------------------------------- views
DEF VIEW_NEAR  EQU 0    ; 8 px cells, one tile each      map $9C00
DEF VIEW_MID   EQU 1    ; 4 px cells, 2x2 cells a tile   map $9800
DEF VIEW_FAR   EQU 2    ; 2 px cells, a bitmap           map $9C00, tiles $8000
DEF VIEW_TITLE EQU 3
DEF NEAR_RADIUS EQU 9   ; largest snowflake that fits the screen in each view
DEF MID_RADIUS  EQU 19

DEF CELLS_PER_FRAME EQU 22  ; what the VBlank handler can draw (10 bytes each)
DEF HOLD_FRAMES     EQU 360 ; how long a finished snowflake stays

; --------------------------------------------------------------------- RAM
SECTION "Cells", WRAM0[$C000]
wCells::    ds 65 * 64      ; row 64 only ever collects neighbour counts
SECTION "Fronts", WRAM0, ALIGN[8]
wFront0::   ds 512          ; addresses of the cells that froze last
wFront1::   ds 512          ; ... and of those freezing now
SECTION "Jobs", WRAM0, ALIGN[8]
wJobs::     ds CELLS_PER_FRAME * 10
wSP::       dw
SECTION "Stack", WRAM0[$DF00]
wStack::    ds $100
wStackTop::

SECTION "HRAM", HRAM
hVars::
hTab::      db              ; scroll table page for this frame
hView::     db              ; view wanted from the next frame on
hFrame::    db              ; set by VBlank
hClock::    db              ; free running frame counter
hJobs::     db              ; cells waiting in wJobs
hMapRow::   db              ; next FarMap row to copy to $9C00, 32 = done
hFade::     db              ; 0 normal ... 3 all white
hFadeDirty:: db
hTens::     db              ; tiles of the two digits
hOnes::     db
hWorstLY::  db              ; latest line at which a VBlank handler finished
hCGB::      db
hGen::      db              ; generation being worked on
hDrawn::    db              ; generation that is completely on screen
hLast::     db              ; generation to stop at
hRadius::   db              ; radius of the starting crystal
hMask::     dw              ; ... and which groups of cells it is made of
hFresh::    db              ; colour bits for this generation
hCur::      db              ; HIGH() of the current front list
hCount::    db              ; cells in it
hLeft::     db
hSrc::      dw
hPad::      db
hPress::    db              ; newly pressed buttons nobody has handled yet
hPaused::   db
hStep::     db
hDone::     db              ; snowflake finished
hRng::      dw
hVarsEnd::
