; ------------------------------------------------------------------ reaper
; The reaper queue is a ring of creature ids in wQueue between wQHead (top,
; next to die) and wQTail.  Newborns join at the tail; every error moves a
; creature one place towards the head (see Error in vm.asm).
SECTION "Reaper", ROM0

; Kill the creature at the top of the queue, or the one behind it when the
; top is the caller (C).  Out: carry set if something died.
Reap::
    ld a, [wNpop]
    or a
    ret z
    ld a, [wQHead]
    ld l, a
    ld h, HIGH(wQueue)
    ld a, [hl]
    cp c
    jr nz, .kill
    ld a, [wNpop]
    cp 2
    jr c, .fail
    inc l
    ld a, [hl]
.kill
    call Kill
    scf
    ret
.fail
    or a
    ret

; Kill creature A (never the one whose registers are loaded in HRAM).
Kill::
    call RecHL
    ld [hl], 0          ; C_FLAGS
    inc l
    ld a, [hli]
    ld [wKillPos], a
    ld a, [hli]
    ld e, a
    ld a, [hli]
    ld d, a
    ld a, [hli]
    ld b, a             ; C_LEN
    inc l               ; skip C_MOVED
    push hl
    call FreeBlock
    pop hl
    ld a, [hli]
    ld e, a
    ld a, [hli]
    ld d, a
    ld a, [hl]          ; C_DLEN
    or a
    jr z, .nodaughter
    ld b, a
    call FreeBlock
.nodaughter
    ; close the gap in the queue: everything above the victim moves down
    ld a, [wKillPos]
    ld e, a
    ld d, HIGH(wQueue)
.shift
    ld a, [wQHead]
    cp e
    jr z, .done
    dec e
    ld a, [de]
    inc e
    ld [de], a
    call RecHL
    inc l
    ld [hl], e
    dec e
    jr .shift
.done
    ld hl, wQHead
    inc [hl]
    ld hl, wNpop
    dec [hl]
    ret
