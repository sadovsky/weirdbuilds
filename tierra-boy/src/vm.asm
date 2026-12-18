; ---------------------------------------------------------------------- VM
; Fetch, dispatch and the 32 instructions.  The running creature's
; registers live in HRAM (hCre...), copied in and out by RunBurst.
SECTION "VM", ROM0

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
; Read the nops after the instruction into hTpl (complemented).
; Out: A = hTplLen = template length (0..MAX_TPL).
ReadTemplate:
    ldh a, [hIP]
    ld l, a
    ldh a, [hIP + 1]
    or HIGH(wSoup)
    ld h, a
    ld de, hTpl
    ld b, 0
.loop
    inc hl
    res 4, h            ; $D000 wraps to $C000
    ld a, [hl]
    and $1F
    cp 2
    jr nc, .end
    xor 1
    ld [de], a
    inc e
    inc b
    ld a, b
    cp MAX_TPL
    jr nz, .loop
.end
    ld a, b
    ldh [hTplLen], a
    ret

; Does the complement template sit at HL?  Z if so.  Preserves HL, BC.
MatchAt:
    push hl
    push bc
    ldh a, [hTplLen]
    ld b, a
    ld de, hTpl
.loop
    ld a, [de]
    ld c, a
    ld a, [hl]
    and $1F
    cp c
    jr nz, .no
    inc e
    inc hl
    res 4, h
    dec b
    jr nz, .loop
.no
    pop bc
    pop hl
    ret

; Forward search, 256 candidates starting right after the template.
; Out: carry set, A = distance, HL = candidate.
SearchFwd:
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
    ldh a, [hTpl]
    ld c, a
    ld b, 0
.loop
    ld a, [hl]
    and $1F
    cp c
    jr z, .verify
.next
    inc hl
    res 4, h
    dec b
    jr nz, .loop
    or a
    ret
.verify
    call MatchAt
    jr nz, .next
    xor a
    sub b
    scf
    ret

; Backward search, B candidates (0 = 256) ending right before the
; instruction.  Out: carry set, HL = candidate.
SearchBwd:
    ldh a, [hTplLen]
    ld c, a
    ldh a, [hIP]
    sub c
    ld l, a
    ldh a, [hIP + 1]
    sbc 0
    and $0F
    or HIGH(wSoup)
    ld h, a
    ldh a, [hTpl]
    ld c, a
.loop
    ld a, [hl]
    and $1F
    cp c
    jr z, .verify
.next
    dec hl
    ld a, h
    and $0F
    or HIGH(wSoup)
    ld h, a
    dec b
    jr nz, .loop
    or a
    ret
.verify
    call MatchAt
    jr nz, .next
    scf
    ret

; Bounded template search.  A = directions (bit 0 forward, bit 1 backward).
; The nearer match wins, forward on a tie.  Out: carry set and DE = the
; address just after the matching template.
Search:
    cp 3
    jr z, .both
    rra
    jr nc, .backonly
    call SearchFwd
    ret nc
    jr .found
.backonly
    ld b, 0
    call SearchBwd
    ret nc
    jr .found
.both
    ; outward: HL walks forward, DE walks backward, one step each per turn
    ldh a, [hTplLen]
    ld c, a
    ldh a, [hIP]
    sub c
    ld e, a
    ldh a, [hIP + 1]
    sbc 0
    and $0F
    or HIGH(wSoup)
    ld d, a
    inc c
    ldh a, [hIP]
    add c
    ld l, a
    ldh a, [hIP + 1]
    adc 0
    and $0F
    or HIGH(wSoup)
    ld h, a
    ldh a, [hTpl]
    ld c, a
    ld b, 0
.loop
    ld a, [hl]
    and $1F
    cp c
    jr z, .verifyf
.nextf
    inc hl
    res 4, h
    ld a, [de]
    and $1F
    cp c
    jr z, .verifyb
.nextb
    dec de
    ld a, d
    and $0F
    or HIGH(wSoup)
    ld d, a
    dec b
    jr nz, .loop
    or a
    ret
.verifyf
    push de
    call MatchAt
    pop de
    jr nz, .nextf
    jr .found
.verifyb
    push hl
    push de
    ld h, d
    ld l, e
    call MatchAt
    pop de
    pop hl
    jr nz, .nextb
    ld h, d
    ld l, e
.found
    xor a               ; B counted down from 0: distance = -B
    sub b
    ldh [hDist], a
    ldh a, [hTplLen]
    add l
    ld e, a
    ld a, h
    adc 0
    and $0F
    ld d, a
    scf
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

; HL = cache key slot for the instruction at hIP, C = low byte of hIP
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
    ld h, HIGH(sJCKey)
ENDM

; The opcode of soup cell DE changed.  Preserves BC, DE.
InvalidateDE::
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
    JC_INDEX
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
    JC_INDEX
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
