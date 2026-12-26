; Echo creatures, sound CPU side (SPC700).
;
; The DSP does all the growing by itself: every 1/32000 s it reads one stereo
; sample from the echo buffer, runs its 8 tap filter over that and the seven
; before it, multiplies by the feedback and writes the result back in place. No voice
; ever plays. This program only sets the rule, drops sparks, and copies rows of
; the buffer out to the main CPU, in step with the DSP.
;
; Time is counted in samples since the DSP's write position passed the start of
; the buffer, so "time mod 512" is where the DSP is.

ECHO    = $6000                 ; one pass: 512 stereo samples, 2 KB
ROW     = $0300                 ; the row being sent
VMAX    = 28                    ; ceiling for the echo volume, of 127: -13 dBFS

CONTROL = $F1
DSPA    = $F2
DSPD    = $F3
PORT0   = $F4
PORT1   = $F5
PORT2   = $F6
PORT3   = $F7
T0DIV   = $FA
T0OUT   = $FD

now     = $00                   ; 16 bit time, in samples, 0 to 31 behind the truth
row     = $02                   ; 16 bit time at which the next row starts
wrk     = $04
k328    = $06                   ; constant 328
hop     = $08                   ; 512 + lean
par     = $10                   ; 16 bytes from the main CPU, a new set every row
p_efb   = $18
p_lean  = $19
p_view  = $1A                   ; bit 0: right ear. bit 1: zoom
p_vol   = $1B
p_spark = $1C                   ; counters: a change is the order
p_hush  = $1D
sparks  = $20
hushes  = $21
hush    = $22                   ; rows of feedback 0 still to go
vol     = $23
rnd     = $24                   ; multiply-with-carry: digit, carry, 0
rowno   = $27
skips   = $28
cnt     = $29

        .org $0400
start:  clrp
        mov x,#$EF
        mov sp,x
        mov a,#0
        mov x,#$00
@zp:    mov !$0000+x,a
        inc x
        cmp x,#$F0
        bne @zp
        mov k328,#<328
        mov k328+1,#>328
        mov rnd,#$5A
        mov rnd+1,#$17

        mov x,#0                ; DSP: everything silent, echo writes off
@dsp:   mov a,!dspinit+x
        bmi @dspok
        mov DSPA,a
        mov a,!dspinit+1+x
        mov DSPD,a
        inc x
        inc x
        bra @dsp
@dspok:
        mov x,#0                ; a new echo length only counts once the old one,
        mov y,#0                ; up to 240 ms, has run out. Wait about 0.4 s.
@w1:    dbnz y,@w1
        dec x
        bne @w1

        mov a,#$55              ; mark the buffer, let the DSP write zeros, and
@mark:                          ; see when it reaches the start
        .rept 8, p
        mov !ECHO+{p}*256+x,a
        .endr
        inc x
        bne @mark
        mov DSPA,#$6C
        mov DSPD,#$00
@sync:  mov a,!ECHO+1
        bne @sync
        mov T0DIV,#8            ; 8 kHz / 8: one tick is 32 samples
        mov CONTROL,#0
        mov CONTROL,#1
        mov PORT0,#0

; ------------------------------------------------------------- one row per turn
main:   call !tick
        call !rand
        movw ya,now             ; The copy takes 205 samples of time to walk 512
        subw ya,row             ; samples of buffer. Started 328 to 503 samples into
        subw ya,k328            ; the row, it neither catches the DSP nor is lapped
        mov x,a
        mov a,y
        bmi main                ; too early
        bne @late
        cmp x,#144
        bcc @go
@late:  inc skips               ; too late: this row is being overwritten
        call !next
        bra main
@go:    call !copy
        call !tick
        call !rules
        call !send
        call !tick
        call !next
        inc rowno
        bra main

next:   mov a,p_lean            ; row += 512 + lean (sign extended)
        mov y,#2
        cmp a,#$80
        bcc @pos
        dec y
@pos:   addw ya,row
        movw row,ya
        ret

tick:   mov y,#32               ; must run at least every 480 samples
        mov a,T0OUT
        mul ya
        addw ya,now
        movw now,ya
        ret

; ------------------------------------------------------- 256 samples, high bytes
copy:   movw ya,row             ; address = (row mod 512) * 4, + ear, + 1
        movw wrk,ya
        asl wrk
        rol wrk+1
        asl wrk
        rol wrk+1
        mov a,p_view
        and a,#1
        asl a
        or a,#1
        or a,wrk
        mov y,a
        mov x,#8                ; every other sample
        mov a,p_view
        and a,#2
        beq @far
        mov x,#4                ; zoom: every sample, the middle half of the ring
        inc wrk+1
        inc wrk+1
@far:   mov a,x
        mov !@step+1,a
        mov a,wrk+1
        and a,#7
        or a,#>ECHO
        mov !@get+2,a
        mov x,#0
        clrc
@get:   mov a,!ECHO+y           ; page is patched
        mov !ROW+x,a
        inc x
        beq @done
        mov a,y
@step:  adc a,#8                ; patched. Carry is always clear here
        mov y,a
        bcc @get
        mov a,!@get+2
        inc a
        and a,#7
        or a,#>ECHO
        mov !@get+2,a
        clrc
        bra @get
@done:  ret

; ------------------------------------------- put the main CPU's settings in place
rules:  mov a,p_hush
        cmp a,hushes
        beq @fir
        mov hushes,a
        mov hush,#3             ; three passes without feedback leave only zeros
@fir:   mov y,#0
        mov x,#$0F
@f1:    mov DSPA,x
        mov a,!par+y
        mov DSPD,a
        mov a,x
        clrc
        adc a,#$10
        mov x,a
        inc y
        cmp y,#8
        bne @f1

        mov a,p_efb
        mov y,hush
        beq @fb
        mov a,#0
@fb:    mov DSPA,#$0D
        mov DSPD,a

        mov a,p_vol             ; volume: one step a row, never above VMAX
        cmp a,#VMAX
        bcc @v1
        mov a,#VMAX
@v1:    cmp a,vol
        beq @v3
        bcs @up
        dec vol
        bra @v3
@up:    inc vol
@v3:    mov DSPA,#$2C
        mov DSPD,vol
        mov DSPA,#$3C
        mov DSPD,vol

        mov a,hush              ; a spark waits until the feedback is back on
        beq @live
        dec hush
        ret
@live:  mov a,p_spark
        cmp a,sparks
        beq @no
        mov sparks,a
        bra spark
@no:    ret

; ------------------------- 32 random stereo samples, well ahead of the DSP
spark:  call !tick
        call !rand
        and a,#127
        clrc
        adc a,#128              ; 128 to 255 ahead
        mov y,#0
        addw ya,now
        movw wrk,ya
        asl wrk
        rol wrk+1
        asl wrk
        rol wrk+1
        mov cnt,#32
@s:     mov a,wrk+1
        and a,#7
        or a,#>ECHO
        mov wrk+1,a
        mov y,#0
        mov a,#0
        mov [wrk]+y,a
        call !rand
        mov y,#1
        mov [wrk]+y,a
        inc y
        mov a,#0
        mov [wrk]+y,a
        call !rand
        mov y,#3
        mov [wrk]+y,a
        mov a,#4
        mov y,#0
        addw ya,wrk
        movw wrk,ya
        dbnz cnt,@s
        ret

rand:   mov a,rnd
        mov y,#MWC
        mul ya
        addw ya,rnd+1
        mov rnd,a
        mov rnd+1,y
        ret

; -------- 87 packets of 3 bytes out, 16 settings back in on the same handshake
send:   mov PORT1,rowno
        mov PORT2,skips
        mov PORT3,hush
        mov PORT0,#1
        mov a,#1
@h:     cmp a,PORT0
        bne @h
        mov a,PORT1
        mov par,a
        mov x,#0
        mov y,#2
@p:     mov a,!ROW+x
        mov PORT1,a
        inc x
        mov a,!ROW+x
        mov PORT2,a
        inc x
        mov a,!ROW+x
        mov PORT3,a
        inc x
        mov PORT0,y
@a:     cmp y,PORT0
        bne @a
        cmp y,#17
        bcs @n
        mov a,PORT1
        mov !par-1+y,a
@n:     inc y
        cmp y,#88
        bne @p
        mov PORT0,#0
        ret

dspinit:
        .db $6C,$20, $5C,$FF, $4C,$00, $0C,$00, $1C,$00, $2C,$00, $3C,$00
        .db $0D,$00, $2D,$00, $3D,$00, $4D,$00, $5D,$00
        .rept 8, v
        .db {v}*16,0, {v}*16+1,0, {v}*16+15,0
        .endr
        .db $6D,>ECHO, $7D,1, $FF
