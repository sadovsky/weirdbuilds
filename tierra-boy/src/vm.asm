; ---------------------------------------------------------------------- VM
; Fetch, dispatch and the 32 instructions.  The running creature's
; registers live in HRAM (hCre...), copied in and out by RunBurst.
SECTION "VM", ROM0

; HL = key slot in cache page \1 for the instruction at hIP, C = low byte
; of hIP
MACRO JC_INDEX
    ldh a, [hIP]
    ld c, a
    rlca
    rlca
    and 3
    ld b, a
    ldh a, [hIP + 1]
    add a
    add a
    or b
    ld l, a
    ld h, HIGH(\1)
ENDM

; Run A instructions of the loaded creature.
VMRun::
    ldh [hBurst], a
VMLoop:
    ldh a, [hIP]
    ld l, a
    ldh a, [hIP + 1]
    or HIGH(wSoup)
    ld h, a
    ld a, [hl]
    and $1F
    add a
    ld l, a
    ld h, HIGH(OpTable)
    ld a, [hli]
    ld h, [hl]
    ld l, a
    jp hl

; IP += 2 (ifz skipping an instruction)
OpNext2:
    call IncIP
; IP += 1, then the per-instruction bookkeeping
OpNext:
    ld hl, hIP
    inc [hl]
    jr nz, OpDone
    inc l
    ld a, [hl]
    inc a
    and $0F
    ld [hl], a
OpDone:
    ld hl, hBurst
    dec [hl]
    jr nz, VMLoop
    ret

IncIP:
    ld hl, hIP
    inc [hl]
    ret nz
    inc l
    ld a, [hl]
    inc a
    and $0F
    ld [hl], a
    ret

; 16-bit countdown at HL; Z when it reaches zero.
DecCounter:
    ld a, [hl]
    sub 1
    ld [hli], a
    ld a, [hl]
    sbc 0
    ld [hld], a
    or [hl]
    ret

; The creature made an error: count it and move one place up the reaper
; queue.
Error:
    ld hl, hErr
    inc [hl]
    jr nz, .counted
    dec [hl]
.counted
    ld a, [wCur]
    call RecHL
    inc l               ; C_QPOS
    ld a, [wQHead]
    cp [hl]
    ret z
    ld e, [hl]
    dec [hl]
    ld d, HIGH(wQueue)
    ld a, [de]
    ld b, a             ; me
    dec e
    ld a, [de]
    ld c, a             ; the creature above
    ld a, b
    ld [de], a
    inc e
    ld a, c
    ld [de], a
    call RecHL
    inc l
    ld [hl], e
    ret

; ---------------------------------------------------------- simple ops
OpNop:
    jp OpNext

OpNot0:
    ld hl, hCX
    ld a, [hl]
    xor 1
    ld [hl], a
    jp OpNext

OpShl:
    ld hl, hCX
    sla [hl]
    inc l
    rl [hl]
    jp OpNext

OpZero:
    xor a
    ldh [hCX], a
    ldh [hCX + 1], a
    jp OpNext

OpIfz:
    ld hl, hCX
    ld a, [hli]
    or [hl]
    jp z, OpNext
    jp OpNext2

OpSubAB:                ; cx = ax - bx
    ld hl, hBX
    ldh a, [hAX]
    sub [hl]
    ldh [hCX], a
    inc l
    ldh a, [hAX + 1]
    sbc [hl]
    ldh [hCX + 1], a
    jp OpNext

OpSubAC:                ; ax = ax - cx
    ld hl, hCX
    ldh a, [hAX]
    sub [hl]
    ldh [hAX], a
    inc l
    ldh a, [hAX + 1]
    sbc [hl]
    ldh [hAX + 1], a
    jp OpNext

OpIncA:
    ld hl, hAX
    jr IncCommon
OpIncB:
    ld hl, hBX
    jr IncCommon
OpIncC:
    ld hl, hCX
IncCommon:
    ld a, [wMutOn]
    or a
    jr nz, .flawcheck
.plain
    inc [hl]
    jp nz, OpNext
    inc l
    inc [hl]
    jp OpNext
.flawcheck
    push hl
    ld hl, wFlaw
    call DecCounter
    pop hl
    jr nz, .plain
    push hl             ; flawed: +2 or +0
    call Rand
    pop hl
    rra
    jr nc, FlawReload
    ld a, [hl]
    add 2
    ld [hli], a
    jr nc, FlawReload
    inc [hl]
FlawReload:
    ld hl, wFlaw
    ld de, wMaskFlaw
    call Reload
    jp OpNext

OpDecC:
    ld hl, hCX
    ld a, [wMutOn]
    or a
    jr nz, .flawcheck
.plain
    ld a, [hl]
    sub 1
    ld [hli], a
    jp nc, OpNext
    dec [hl]
    jp OpNext
.flawcheck
    push hl
    ld hl, wFlaw
    call DecCounter
    pop hl
    jr nz, .plain
    push hl             ; flawed: -0 or -2
    call Rand
    pop hl
    rra
    jr c, FlawReload
    ld a, [hl]
    sub 2
    ld [hli], a
    jr nc, FlawReload
    dec [hl]
    jr FlawReload

; ---------------------------------------------------------------- stack
; 4-entry circular stack in hStack.
PushDE:
    ldh a, [hSP]
    inc a
    and 3
    ldh [hSP], a
    add a
    add LOW(hStack)
    ld l, a
    ld h, $FF
    ld [hl], e
    inc l
    ld [hl], d
    ret

PopDE:
    ldh a, [hSP]
    ld c, a
    add a
    add LOW(hStack)
    ld l, a
    ld h, $FF
    ld a, [hli]
    ld e, a
    ld d, [hl]
    ld a, c
    dec a
    and 3
    ldh [hSP], a
    ret

OpPushA:
    ld hl, hAX
    jr PushCommon
OpPushB:
    ld hl, hBX
    jr PushCommon
OpPushC:
    ld hl, hCX
    jr PushCommon
OpPushD:
    ld hl, hDX
PushCommon:
    ld a, [hli]
    ld e, a
    ld d, [hl]
    call PushDE
    jp OpNext

OpPopA:
    call PopDE
    ld hl, hAX
    jr PopCommon
OpPopB:
    call PopDE
    ld hl, hBX
    jr PopCommon
OpPopC:
    call PopDE
    ld hl, hCX
    jr PopCommon
OpPopD:
    call PopDE
    ld hl, hDX
PopCommon:
    ld [hl], e
    inc l
    ld [hl], d
    jp OpNext

OpRet:
    call PopDE
SetIPDE:
    ld a, e
    ldh [hIP], a
    ld a, d
    and $0F
    ldh [hIP + 1], a
    jp OpDone

OpMovCD:
    ldh a, [hCX]
    ldh [hDX], a
    ldh a, [hCX + 1]
    ldh [hDX + 1], a
    jp OpNext

OpMovAB:
    ldh a, [hAX]
    ldh [hBX], a
    ldh a, [hAX + 1]
    ldh [hBX + 1], a
    jp OpNext

; ------------------------------------------------------------- mov_iab
; [ax] = [bx], allowed only inside the creature's own block or its
; daughter block.
OpMovIAB:
    ldh a, [hAX]
    ld e, a
    ldh a, [hAX + 1]
    and $0F
    ld d, a             ; DE = destination cell
    ld hl, hStart
    ld a, e
    sub [hl]
    ld c, a
    inc l
    ld a, d
    sbc [hl]
    jr nz, .notown
    ldh a, [hLen]
    ld b, a
    ld a, c
    cp b
    jr c, .write
.notown
    ld hl, hDStart
    ld a, e
    sub [hl]
    ld c, a
    inc l
    ld a, d
    sbc [hl]
    jr nz, .deny
    ldh a, [hDLen]
    ld b, a
    ld a, c
    cp b
    jr nc, .deny
    ld hl, hMoved       ; count instructions copied into the daughter
    inc [hl]
    jr nz, .write
    dec [hl]
.write
    ldh a, [hBX]
    ld l, a
    ldh a, [hBX + 1]
    and $0F
    or HIGH(wSoup)
    ld h, a
    ld a, [hl]
    and $1F
    ld c, a
    ld a, [wMutOn]
    or a
    jr z, .store
    ld hl, wCopy
    call DecCounter
    jr nz, .store
    call Rand           ; copy error: flip one opcode bit
    and 7
    add LOW(BitTable)
    ld l, a
    ld h, HIGH(BitTable)
    ld a, [hl]
    xor c
    or $80
    ld c, a
    push bc
    push de
    ld hl, wCopy
    ld de, wMaskCopy
    call Reload
    pop de
    pop bc
.store
    ld a, d
    or HIGH(wSoup)
    ld h, a
    ld l, e
    ld a, [hl]
    ld b, a
    xor c
    and $1F
    jr z, .sameop       ; opcode unchanged: the jump cache stays valid
    push hl
    call InvalidateDE
    pop hl
.sameop
    ld a, b
    and $60
    or c
    ld [hl], a
    jp OpNext
.deny
    call Error
    jp OpNext

; ------------------------------------------------------------ templates
; A template is the run of nops (at most MAX_TPL) after an instruction.
; Searching for its complement is done with a rolling comparison: the nop
; bits of the cells walked over are shifted into one byte and compared
; with the wanted pattern under a mask, so every cell costs the same few
; cycles however long the template is and however many near misses the
; soup holds.  Worst case (both directions to the limit) is about 12,000
; machine cycles, well inside one frame.

; Read the template after the instruction at hIP.
; Out: A = hTplLen = length; hPatF / hPatB = the complement as it must
; appear walking forward / backward; hMask = low `length` bits set.
ReadTemplate:
    ldh a, [hIP]
    ld l, a
    ldh a, [hIP + 1]
    or HIGH(wSoup)
    ld h, a
    ld de, $0001        ; D = forward pattern, E = 1 << length
    ld bc, 0            ; B = length, C = backward pattern
.loop
    inc l
    jr nz, .samepage
    inc h
    res 4, h            ; $D000 wraps to $C000
.samepage
    ld a, [hl]
    and $1F
    cp 2
    jr nc, .end
    xor 1               ; the complement; carry is clear
    jr z, .shift
    ld a, c
    or e
    ld c, a
    scf
.shift
    rl d
    sla e
    inc b
    ld a, b
    cp MAX_TPL
    jr nz, .loop
.end
    ld a, d
    ldh [hPatF], a
    ld a, c
    ldh [hPatB], a
    ld a, e
    dec a
    ldh [hMask], a
    ld a, b
    ldh [hTplLen], a
    ret

MACRO STEP_F
    inc l
    jr nz, .stepped\@
    inc h
    res 4, h
.stepped\@
ENDM

MACRO STEP_B
    ld a, l
    dec l
    or a
    jr nz, .stepped\@
    dec h
    set 6, h            ; $BFxx -> $CFxx
    res 5, h
    res 4, h
.stepped\@
ENDM

; Walk the soup from HL looking for the pattern.  \1 = F or B.
; In:  HL = first cell, B = candidates to try (0 = 256).
; Out: carry set on a match, HL = the cell that completed it,
;      B = candidates that were left, counting this one.
MACRO SCAN
    ldh a, [hPat\1]
    ld e, a
    ldh a, [hTplLen]
    ld d, a             ; nops still needed before a window is complete
    dec a
    jr z, .fill\@
    ldh [hTmp], a       ; the first length-1 cells cannot complete a match
.pre\@
    ld a, [hl]
    and $1F
    srl a
    jr nz, .prebad\@
    rl c
    dec d
    jr .prenext\@
.prebad\@
    ldh a, [hTplLen]
    ld d, a
.prenext\@
    STEP_\1
    ldh a, [hTmp]
    dec a
    ldh [hTmp], a
    jr nz, .pre\@
.fill\@                 ; D = nops still needed
    ld a, [hl]
    and $1F
    srl a
    jr nz, .fbad\@
    rl c
    dec d
    jr nz, .fnext\@
    ldh a, [hMask]      ; window complete: D becomes the mask
    ld d, a
    jr .cmp\@
.fbad\@
    ldh a, [hTplLen]
    ld d, a
.fnext\@
    STEP_\1
    dec b
    jr nz, .fill\@
    or a
    ret
.check\@                ; C = last 8 nop bits, D = mask, E = pattern
    ld a, [hl]
    and $1F
    srl a
    jr nz, .cbad\@
    rl c
.cmp\@
    ld a, c
    xor e
    and d
    jr z, .hit\@
    STEP_\1
    dec b
    jr nz, .check\@
    or a
    ret
.cbad\@
    ldh a, [hTplLen]
    ld d, a
    jr .fnext\@
.hit\@
    scf
    ret
ENDM

ScanFwd:
    SCAN F
ScanBwd:
    SCAN B

; HL = first cell of the forward walk (right after the template)
FwdStart:
    ldh a, [hTplLen]
    inc a
    ld c, a
    ldh a, [hIP]
    add c
    ld l, a
    ldh a, [hIP + 1]
    adc 0
    and $0F
    or HIGH(wSoup)
    ld h, a
    ret

; HL = first cell of the backward walk (right before the instruction)
BwdStart:
    ldh a, [hIP]
    sub 1
    ld l, a
    ldh a, [hIP + 1]
    sbc 0
    and $0F
    or HIGH(wSoup)
    ld h, a
    ret

; Bounded template search.  A = directions (bit 0 forward, bit 1 backward).
; The nearer match wins, forward on a tie.  Out: carry set, DE = the
; address just after the matching template, hDist = its distance.
Search:
    ldh [hDir], a
    JC_INDEX sNCKey
    ld a, c
    and 63
    or $80
    cp [hl]
    jr nz, .search
    set 6, l
    ld a, [wEpoch]
    cp [hl]
    jr nz, .search
    res 6, l
    set 7, l
    ld a, [wEpoch + 1]
    cp [hl]
    jr nz, .search
    or a                ; known to fail, and nothing has changed since
    ret
.search
    ldh a, [hDir]
    call SearchRaw
    ret c
    JC_INDEX sNCKey     ; remember the failure
    ld a, c
    and 63
    or $80
    ld [hl], a
    set 6, l
    ld a, [wEpoch]
    ld [hl], a
    res 6, l
    set 7, l
    ld a, [wEpoch + 1]
    ld [hl], a
    or a
    ret

SearchRaw:
    cp 3
    jr z, .both
    rra
    jr nc, .backonly
    call FwdStart
    ld b, 0
    call ScanFwd
    ret nc
    xor a
.fwdfound               ; A = candidates offered
    sub b
    ldh [hDist], a
    inc hl
    ld e, l
    ld a, h
    and $0F
    ld d, a
    scf
    ret
.backonly
    call BwdStart
    ld b, 0
    call ScanBwd
    ret nc
    call .bwdfound
    scf
    ret
.both
    call BwdStart
    ld b, 0
    call ScanBwd
    jr nc, .fwdonly
    call .bwdfound
    push de
    ldh a, [hDist]      ; forward wins if it is at least as near
    inc a
    ldh [hLimit], a
    ld b, a
    call FwdStart
    call ScanFwd
    pop de
    ccf
    ret c               ; nothing nearer ahead: the match behind stands
    ldh a, [hLimit]
    jr .fwdfound
.fwdonly
    call FwdStart
    ld b, 0
    call ScanFwd
    ret nc
    xor a
    jr .fwdfound
.bwdfound               ; HL = lowest cell of the match, B = candidates left
    xor a
    sub b
    ldh [hDist], a
    ldh a, [hTplLen]
    add l
    ld e, a
    ld a, h
    adc 0
    and $0F
    ld d, a
    ret

; DE = address of the instruction after the template
AfterTplDE:
    ldh a, [hTplLen]
    inc a
    ld c, a
    ldh a, [hIP]
    add c
    ld e, a
    ldh a, [hIP + 1]
    adc 0
    and $0F
    ld d, a
    ret

; ------------------------------------------------------------ jump cache
; In the ancestor's copy loop one instruction in ten is a `jmp` whose
; template search costs far more than everything else in the loop.  The
; result of a search depends only on the soup cells it looked at, so the
; target of a jmp/jmpb is remembered, one entry per 64-cell chunk of the
; soup (keyed by the address of the jmp).  Only searches that stayed
; within 64 cells of the instruction are remembered, and any change to an
; opcode drops the entries of the chunk it is in and of both neighbours,
; so a remembered target is always what a fresh search would return.
; This is invisible to the Tierra rules: the bit-exact tests against the
; reference cover it.
DEF JC_MAX_DIST EQU 40


; Failed searches are remembered too (they are the expensive ones: both
; directions to the limit).  A failure depends on every cell in reach, so
; these entries carry the value of wEpoch, a counter of opcode changes
; anywhere in the soup, and are only believed while it has not moved.

; The opcode of soup cell DE changed.  Preserves BC, DE.
InvalidateDE::
    ld hl, wEpoch
    inc [hl]
    jr nz, .epoch
    inc hl
    inc [hl]
    call z, ClearFailures   ; the counter wrapped: forget them all
.epoch
    ld a, e
    rlca
    rlca
    and 3
    ld l, a
    ld a, d
    add a
    add a
    or l
    and 63
    ld l, a
    ld h, HIGH(sJCKey)
    ld [hl], 0
    inc a
    and 63
    ld l, a
    ld [hl], 0
    sub 2
    and 63
    ld l, a
    ld [hl], 0
    ret

InvalidateAll::
    ld hl, sJCKey
    xor a
    ld b, 64
.loop
    ld [hli], a
    dec b
    jr nz, .loop
    ; fall through

; Preserves BC, DE.
ClearFailures:
    push bc
    ld hl, sNCKey
    xor a
    ld b, 64
.loop
    ld [hli], a
    dec b
    jr nz, .loop
    pop bc
    ret

TplFail:
    call Error
SkipTpl:
    call AfterTplDE
    jp SetIPDE

JmpAX:
    ldh a, [hAX]
    ld e, a
    ldh a, [hAX + 1]
    ld d, a
    jp SetIPDE

OpJmp:
    ld a, 3
    jr JmpCommon
OpJmpB:
    ld a, 2
JmpCommon:
    ldh [hDir], a
    ; ---- jump cache (see the note at InvalidateDE)
    JC_INDEX sJCKey
    ld a, c
    and 63
    or $80
    cp [hl]
    jr nz, .miss
    set 6, l
    ld e, [hl]
    res 6, l
    set 7, l
    ld d, [hl]
    jp SetIPDE
.miss
    call ReadTemplate
    or a
    jr z, JmpAX
    ldh a, [hDir]
    call Search
    jr nc, TplFail
    ldh a, [hDist]
    cp JC_MAX_DIST + 1
    jp nc, SetIPDE
    JC_INDEX sJCKey
    ld a, c
    and 63
    or $80
    ld [hl], a
    set 6, l
    ld [hl], e
    res 6, l
    set 7, l
    ld [hl], d
    jp SetIPDE

OpCall:
    call ReadTemplate
    or a
    jr z, .useax
    ld a, 3
    call Search
    jr nc, TplFail
    push de
    call AfterTplDE
    call PushDE
    pop de
    jp SetIPDE
.useax
    call AfterTplDE
    call PushDE
    jp JmpAX

OpAdr:
    ld a, 3
    jr AdrCommon
OpAdrB:
    ld a, 2
    jr AdrCommon
OpAdrF:
    ld a, 1
AdrCommon:
    ldh [hDir], a
    call ReadTemplate
    or a
    jp z, TplFail
    ldh a, [hDir]
    call Search
    jp nc, TplFail
    ld a, e
    ldh [hAX], a
    ld a, d
    ldh [hAX + 1], a
    ldh a, [hTplLen]
    ldh [hCX], a
    xor a
    ldh [hCX + 1], a
    jp SkipTpl

; --------------------------------------------------------- mal / divide
OpMal:
    ldh a, [hCX + 1]
    or a
    jr nz, .err
    ldh a, [hCX]
    cp MIN_SIZE
    jr c, .err
    ldh a, [hDLen]      ; an unused daughter block is released first
    or a
    jr z, .nodaughter
    ld b, a
    ldh a, [hDStart]
    ld e, a
    ldh a, [hDStart + 1]
    ld d, a
    call FreeBlock
    xor a
    ldh [hDLen], a
.nodaughter
    ld a, [wCur]
    ld c, a
    ldh a, [hCX]
    call Alloc
    jr nc, .err
    ld a, l
    ldh [hDStart], a
    ldh [hAX], a
    ld a, h
    and $0F
    ldh [hDStart + 1], a
    ldh [hAX + 1], a
    ldh a, [hCX]
    ldh [hDLen], a
    xor a
    ldh [hMoved], a
    jp OpNext
.err
    call Error
    jp OpNext

OpDivide:
    ldh a, [hDLen]
    or a
    jr z, .err
    ld b, a
    srl a
    srl a
    ld c, a
    ld a, b
    sub c
    ld c, a             ; at least 3/4 of the daughter must be written
    ldh a, [hMoved]
    cp c
    jr c, .err
    ldh a, [hGen]
    inc a
    jr nz, .gen
    dec a
.gen
    ld [wNGen], a
    ldh a, [hDStart]
    ld e, a
    ldh a, [hDStart + 1]
    ld d, a
    ld a, [wCur]
    ld c, a
    call NewCreature
    xor a
    ldh [hDLen], a
    ld a, [wCur]
    call RecHL
    ld a, l
    add C_IDLE
    ld l, a
    ld [hl], 0
    jp OpNext
.err
    call Error
    jp OpNext

SECTION "OpTable", ROM0, ALIGN[8]
OpTable:
    dw OpNop, OpNop, OpNot0, OpShl, OpZero, OpIfz, OpSubAB, OpSubAC
    dw OpIncA, OpIncB, OpDecC, OpIncC, OpPushA, OpPushB, OpPushC, OpPushD
    dw OpPopA, OpPopB, OpPopC, OpPopD, OpJmp, OpJmpB, OpCall, OpRet
    dw OpMovCD, OpMovAB, OpMovIAB, OpAdr, OpAdrB, OpAdrF, OpMal, OpDivide
