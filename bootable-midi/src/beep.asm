; beep.asm - milestone 1 payload: prove the polyglot shell boots.
; Restores the INT 0 vector the header decode scribbled on, plays one
; 440 Hz beep for half a second on the PC speaker, then halts.
; It does not look at the note events (src/boot.asm does that).

        bits 16
        cpu 186

%ifndef CODE_ORG
%define CODE_ORG 0x7C1A
%endif
        org CODE_ORG

start:
        cli
        xor     ax, ax
        mov     ds, ax
        mov     es, ax
        mov     ss, ax
        mov     sp, 0x7C00
        cld
        xor     di, di
        mov     ax, int0
        stosw                   ; INT 0 vector -> our iret
        mov     [di], ds
        sti

        mov     al, 0xB6        ; PIT channel 2, lo/hi, square wave
        out     0x43, al
        mov     ax, 1193182 / 440
        out     0x42, al
        mov     al, ah
        out     0x42, al
        in      al, 0x61
        or      al, 0x03
        out     0x61, al        ; speaker on

        mov     cx, 500000 >> 16
        mov     dx, 500000 & 0xFFFF
        mov     ah, 0x86
        int     0x15            ; wait 0.5 s

        in      al, 0x61
        and     al, 0xFC
        out     0x61, al        ; speaker off
.halt:
        hlt
        jmp     .halt

int0:
        iret
