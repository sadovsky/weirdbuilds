; "Two Lives" - the cartridge's song. Original tune written for this project.
; A minor, 4/4, 24 bars: A (8 bars)  B (8 bars)  A' (8 bars), then loop.
; One step = a 16th note = TEMPO frames; 24 bars = 2688 frames = 45.0 s.
INCLUDE "freq.inc"

DEF TEMPO      EQU 7        ; frames per 16th (~128 bpm)
DEF BAR_STEPS  EQU 16
DEF SONG_BARS  EQU 24

DEF KICK  EQU 1
DEF SNARE EQU 2
DEF HAT   EQU 3

MACRO pat                   ; pat Label
\1:
    DEF _steps = 0
ENDM
MACRO n                     ; n note, steps
    db \1, (\2) * TEMPO
    DEF _steps += \2
ENDM
MACRO endpat
    ASSERT _steps == BAR_STEPS, "pattern is not exactly one bar"
    db $FF
ENDM
MACRO arp                   ; arp low, high, mid  -> eight 8th notes
    REPT 2
        n \1, 2
        n \2, 2
        n \3, 2
        n \2, 2
    ENDR
ENDM
MACRO bass                  ; bass root, fifth
    n \1, 3
    n REST, 1
    n \1, 2
    n \1 + 12, 2
    n \1, 3
    n REST, 1
    n \2, 2
    n \1, 2
ENDM

SECTION "song", ROMX, BANK[1]

; ---- order lists: one pattern per bar ----
Order1::
    dw L1, L2, L3, L4, L1, L6, L7, L8
    dw L9, L10, L11, L12, L9, L14, L15, L16
    dw L1, L2, L3, L4, L1, L6, L7, L24
.end
    dw 0, Order1
Order2::
    dw H_Am, H_F, H_C, H_G, H_Am, H_F, H_C, H_G
    dw H_F, H_G, H_Em, H_Am, H_F, H_G, H_C, H_E
    dw H_Am, H_F, H_C, H_G, H_Am, H_F, H_C, H_G
.end
    dw 0, Order2
Order3::
    dw B_Am, B_F, B_C, B_G, B_Am, B_F, B_C, B_G
    dw B_F, B_G, B_Em, B_Am, B_F, B_G, B_C, B_E
    dw B_Am, B_F, B_C, B_G, B_Am, B_F, B_C, B_G
.end
    dw 0, Order3
Order4::
    dw D_A, D_A, D_A, D_B, D_A, D_A, D_A, D_Fill
    dw D_B, D_A, D_B, D_A, D_B, D_A, D_B, D_Fill
    dw D_A, D_A, D_A, D_B, D_A, D_A, D_A, D_Fill
.end
    dw 0, Order4

    ASSERT Order1.end - Order1 == SONG_BARS * 2
    ASSERT Order2.end - Order2 == SONG_BARS * 2
    ASSERT Order3.end - Order3 == SONG_BARS * 2
    ASSERT Order4.end - Order4 == SONG_BARS * 2

; ---- CH1: lead ----
    pat L1                  ; Am
    n E_5, 4
    n A_5, 2
    n G_5, 2
    n E_5, 4
    n C_5, 2
    n D_5, 2
    endpat
    pat L2                  ; F
    n C_5, 4
    n F_5, 2
    n E_5, 2
    n C_5, 4
    n A_4, 4
    endpat
    pat L3                  ; C
    n E_5, 4
    n G_5, 2
    n E_5, 2
    n D_5, 2
    n C_5, 2
    n D_5, 4
    endpat
    pat L4                  ; G
    n D_5, 6
    n B_4, 2
    n G_4, 4
    n B_4, 2
    n D_5, 2
    endpat
    pat L6                  ; F
    n F_5, 4
    n A_5, 2
    n G_5, 2
    n F_5, 4
    n E_5, 2
    n C_5, 2
    endpat
    pat L7                  ; C
    n E_5, 2
    n G_5, 2
    n C_6, 4
    n B_5, 2
    n G_5, 2
    n E_5, 4
    endpat
    pat L8                  ; G
    n D_5, 4
    n G_5, 4
    n B_5, 4
    n REST, 2
    n G_5, 2
    endpat
    pat L9                  ; F
    n A_5, 6
    n F_5, 2
    n C_5, 4
    n F_5, 4
    endpat
    pat L10                 ; G
    n B_5, 6
    n G_5, 2
    n D_5, 4
    n G_5, 4
    endpat
    pat L11                 ; Em
    n G_5, 2
    n E_5, 2
    n B_4, 2
    n E_5, 2
    n G_5, 2
    n B_5, 2
    n G_5, 4
    endpat
    pat L12                 ; Am
    n A_5, 8
    n E_5, 4
    n C_5, 4
    endpat
    pat L14                 ; G
    n B_5, 6
    n G_5, 2
    n D_6, 4
    n B_5, 4
    endpat
    pat L15                 ; C
    n C_6, 4
    n G_5, 2
    n E_5, 2
    n C_6, 2
    n G_5, 2
    n E_5, 2
    n G_5, 2
    endpat
    pat L16                 ; E
    n B_5, 4
    n Gs5, 4
    n E_5, 4
    n Gs5, 2
    n B_5, 2
    endpat
    pat L24                 ; G -> turnaround into the loop
    n D_5, 2
    n G_5, 2
    n B_5, 2
    n D_6, 2
    n B_5, 2
    n G_5, 2
    n Gs5, 2
    n B_5, 2
    endpat

; ---- CH2: arpeggios ----
    pat H_Am
    arp A_3, E_4, C_4
    endpat
    pat H_F
    arp F_3, C_4, A_3
    endpat
    pat H_C
    arp C_4, G_4, E_4
    endpat
    pat H_G
    arp G_3, D_4, B_3
    endpat
    pat H_Em
    arp E_3, B_3, G_3
    endpat
    pat H_E
    arp E_3, B_3, Gs3
    endpat

; ---- CH3: bass (sounds an octave below the written note) ----
    pat B_Am
    bass A_3, E_4
    endpat
    pat B_F
    bass F_3, C_4
    endpat
    pat B_C
    bass C_3, G_3
    endpat
    pat B_G
    bass G_3, D_4
    endpat
    pat B_Em
    bass E_3, B_3
    endpat
    pat B_E
    bass E_3, B_3
    endpat

; ---- CH4: drums ----
    pat D_A
    n KICK, 2
    n HAT, 2
    n SNARE, 2
    n HAT, 2
    n KICK, 2
    n KICK, 2
    n SNARE, 2
    n HAT, 2
    endpat
    pat D_B
    n KICK, 2
    n HAT, 2
    n SNARE, 2
    n KICK, 2
    n HAT, 2
    n KICK, 2
    n SNARE, 2
    n HAT, 1
    n HAT, 1
    endpat
    pat D_Fill
    n KICK, 2
    n HAT, 2
    n SNARE, 2
    n HAT, 2
    n KICK, 2
    n SNARE, 2
    n SNARE, 1
    n SNARE, 1
    n SNARE, 1
    n SNARE, 1
    endpat
