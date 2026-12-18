; -------------------------------------------------------------------- save
; Cartridge RAM bank 1 (battery backed):
;   $A000  "TBS1"
;   $A004  soup (4096)  table (3072)  queue (256)  VM block (26)
;   then the genebank: count, then count * (length, hash lo, hash hi, n)
; Bank 0 is the tile shadow buffer, so drawing is held while bank 1 is in.
SECTION "Save", ROM0

DEF SAVE_SOUP  EQU SAVE_BASE + 4
DEF SAVE_TABLE EQU SAVE_SOUP + SOUP_SIZE
DEF SAVE_QUEUE EQU SAVE_TABLE + MAXC * REC
DEF SAVE_VM    EQU SAVE_QUEUE + 256
DEF SAVE_GENES EQU SAVE_VM + (wVMEnd - wVM)

SaveBank:
    ld a, 1
    ld [wSaving], a
    call StopHDMA
    ld a, 1
    ld [$4000], a
    ret

ShadowBank:
    xor a
    ld [$4000], a
    ld [wSaving], a
    ret

SaveState::
    call SaveBank
    xor a
    ld [SAVE_BASE], a           ; invalid until complete
    ld hl, wSoup
    ld de, SAVE_SOUP
    ld bc, SOUP_SIZE
    call CopyMem
    ld hl, wTable
    ld bc, MAXC * REC
    call CopyMem
    ld hl, wQueue
    ld bc, 256
    call CopyMem
    ld hl, wVM
    ld bc, wVMEnd - wVM
    call CopyMem
    call BuildGenebank
    ld hl, SaveMagic
    ld de, SAVE_BASE
    ld bc, 4
    call CopyMem
    jp ShadowBank

SaveMagic: db "TBS1"

; Z if cartridge RAM holds a complete save.
HaveSave::
    call SaveBank
    ld hl, SaveMagic
    ld de, SAVE_BASE
    ld b, 4
.loop
    ld a, [de]
    cp [hl]
    jr nz, .out
    inc hl
    inc de
    dec b
    jr nz, .loop
.out
    push af
    call ShadowBank
    pop af
    ret

LoadState::
    call SaveBank
    ld hl, SAVE_SOUP
    ld de, wSoup
    ld bc, SOUP_SIZE
    call CopyMem
    ld de, wTable
    ld bc, MAXC * REC
    call CopyMem
    ld de, wQueue
    ld bc, 256
    call CopyMem
    ld de, wVM
    ld bc, wVMEnd - wVM
    call CopyMem
    call ShadowBank
    call InvalidateAll
    ld a, LOW(wSoup)
    ld [wHint], a
    ld a, HIGH(wSoup)
    ld [wHint + 1], a
    ld a, 1
    ldh [hPaused], a
    ret

; Genebank: one entry per distinct (length, hash) among the living.
; hash: h = rol16(h) ^ opcode over the genome.
BuildGenebank:
    xor a
    ld [SAVE_GENES], a
    ld hl, wTable
    ld c, MAXC
.creature
    ld a, [hl]
    or a
    jr z, .next
    push hl
    push bc
    inc l
    inc l
    ld a, [hli]
    ld e, a
    ld a, [hli]
    or HIGH(wSoup)
    ld d, a             ; DE = genome
    ld b, [hl]          ; length
    ld c, b
    ld hl, 0
.hash
    add hl, hl
    jr nc, .norot
    inc l
.norot
    ld a, [de]
    and $1F
    xor l
    ld l, a
    inc de
    dec b
    jr nz, .hash
    ld a, l
    ld [wHashLo], a
    ld a, h
    ld [wHashHi], a
    ; look the genotype up
    ld a, [SAVE_GENES]
    ld b, a
    ld hl, SAVE_GENES + 1
    or a
    jr z, .append
.find
    ld a, [hli]
    cp c
    jr nz, .miss3
    ld a, [wHashLo]
    cp [hl]
    jr nz, .miss3
    inc hl
    ld a, [wHashHi]
    cp [hl]
    jr nz, .miss2
    inc hl
    inc [hl]
    jr .counted
.miss3
    inc hl
.miss2
    inc hl
    inc hl
    dec b
    jr nz, .find
.append
    ld a, c
    ld [hli], a
    ld a, [wHashLo]
    ld [hli], a
    ld a, [wHashHi]
    ld [hli], a
    ld [hl], 1
    ld hl, SAVE_GENES
    inc [hl]
.counted
    pop bc
    pop hl
.next
    ld a, l
    add REC
    ld l, a
    jr nc, .nc
    inc h
.nc
    dec c
    jr nz, .creature
    ret
