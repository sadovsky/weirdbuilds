; ------------------------------------------------------------------- WRAM
SECTION "Soup", WRAM0[$C000]
wSoup::     ds SOUP_SIZE        ; one Tierra instruction per byte

SECTION "Vars", WRAMX[$D000], BANK[1]
wSentinel:: db                  ; $60: "allocated" cell that ends the soup
wGuard::    db                  ; $00: stops the allocator's skip loop
; --- VM state block: compared byte for byte with Tierra.vm_bytes() ---
wVM::
wRng::        dw
wCosmic::     dw
wCopy::       dw
wFlaw::       dw
wMaskCosmic:: dw
wMaskCopy::   dw
wMaskFlaw::   dw
wMutOn::      db                ; mutation rate 0..3
wCur::        db                ; creature holding the CPU
wSlice::      db                ; instructions left in its slice
wNpop::       db
wFree::       dw                ; free soup cells
wQHead::      db
wQTail::      db
wTotal::      ds 4              ; instructions executed
wVMEnd::
; --- everything below is ROM-side bookkeeping, not part of the spec ---
wHint::       dw                ; no free cell below this address
wEpoch::      dw                ; opcode changes so far (see vm.asm)
wASize::      db
wAMe::        db
wNGen::       db
wNSlot::      db
wKillPos::    db
wBurstN::     db
wLimitOn::    db                ; test hook: stop when wTotal == wLimit
wLimit::      ds 4
wStepReq::    db                ; single steps pending while paused
wAnyDirty::   db
wScanPos::    db
wShPtr::      dw
wDQCount::    db                ; DMG dirty-tile queue for the VBlank copy
wDQ::         ds DMG_TILES_PER_FRAME
wTextDirty::  db
wText::       ds 40             ; two stats rows (tile indices)
wOAM::        ds 4 * (N_MARKERS + 1)
wSaving::     db
wTurbo::      db
wCombo::      db
wCurX::       db
wCurY::       db
wInsSlot::    db
wInsTop::     db
wPrevTotal::  dw
wIPS::        dw
wCensus::     ds 4
wMaxGen::     db
wLine::       ds 20
wHashLo::     db
wHashHi::     db
wStatic::     db

SECTION "Table", WRAMX[$D100], BANK[1]
wTable::    ds MAXC * REC       ; creature records
SECTION "Queue", WRAMX[$DD00], BANK[1]
wQueue::    ds 256              ; reaper queue (ring of creature ids)
SECTION "Dirty", WRAMX[$DE00], BANK[1]
wDirty::    ds 256              ; one flag per soup tile
SECTION "Stack", WRAMX[$DF00], BANK[1]
wStack::    ds 256
wStackTop::

; -------------------------------------------- cartridge RAM, bank 0
SECTION "Shadow", SRAM[$A000], BANK[0]
sShadow::   ds $1000            ; 256 soup tiles, streamed to VRAM
SECTION "JumpCache", SRAM[$B000], BANK[0]
sJCKey::    ds 64               ; $80 | (ip & 63), 0 = empty
sJCLo::     ds 64               ; target, low byte
            ds 64               ; target, high byte
            ds 64
sNCKey::    ds 64               ; failed searches: $80 | (ip & 63)
            ds 128              ; wEpoch when the search failed

; ------------------------------------------------------------------- HRAM
SECTION "HRAM", HRAM
hCre::                          ; working copy of record bytes 2..29
hStart::    dw
hLen::      db
hMoved::    db
hDStart::   dw
hDLen::     db
hErr::      db
hIP::       dw
hAX::       dw
hBX::       dw
hCX::       dw
hDX::       dw
hSP::       db
hGen::      db
hStack::    ds 8
hBurst::    db
hTplLen::   db
hPatF::     db
hPatB::     db
hMask::     db
hLimit::    db
hDir::      db
hDist::     db
hRow::      db
hIsCGB::    db
hFrameFlag:: db
hFrame::    db
hPaused::   db
hDone::     db                  ; test hook: limit reached
hMode::     db                  ; 0 soup view, 1 text screen
hLcdcTop::  db
hLcdcBot::  db
hHalf::     db
hJoy::      db
hJoyNew::   db
hJoyRel::   db
hTmp::      db
