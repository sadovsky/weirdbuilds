; boot.asm - the PC-speaker MIDI player that lives inside song.mid
;
; This blob is the *data* of an "Instrument Name" meta event (FF 04 len ...)
; at file offset 0x16.  The BIOS loads the .mid at 0000:7C00 and jumps to
; its first byte; the SMF header then decodes as (mostly) harmless x86 and
; execution falls through into this code.  See README.md for the byte map.
;
; The player does not carry its own copy of the song: it walks the MTrk
; chunk of the very file it sits in, starting at the first event (0x7C16),
; which is this code's own meta event and gets skipped by its length like
; any other meta event.
;
; Assemble:  nasm -f bin -DCODE_ORG=0x7C1B src/boot.asm   (tools/mkmidi.py does it)
;   CODE_ORG = 0x7C1A if the event length fits one VLQ byte (< 128 bytes),
;   0x7C1B / 0x7C1C if it needs two (this player does; mkmidi.py picks).
;
; Needs an 80186+ (push imm16 in the header decode; shl r,imm here).

        bits 16
        cpu 186

%ifndef CODE_ORG
%define CODE_ORG 0x7C1B
%endif
        org CODE_ORG

LOAD    equ 0x7C00
TRACK   equ LOAD + 0x16         ; first MTrk event (delta byte of the code event)
TRKLEN  equ LOAD + 0x12         ; big-endian 32-bit MTrk length
PIT_HZ  equ 1193182

; Time base.  The file has 3072 ticks per quarter note; the generator keeps
; every delta time a multiple of 16 ticks.  One "step" = 16 ticks.
;   PIT counts per step = tempo[us/quarter] * 1.193182 * 16 / 3072
;                       = tempo / 160.914 = (tempo << 8) / 41194
STEP_SHIFT equ 4
TEMPO_DIV  equ 41194
DEFAULT_K  equ ((500000 << 8) + TEMPO_DIV / 2) / TEMPO_DIV   ; 120 bpm until a Set Tempo

; register use in the main loop
;   si = read pointer into the track      ch = running status
;   dh = key currently sounding           bp = last PIT counter reading
;   [debt_hi]:di = PIT counts still to wait before the next event (signed;
;                  negative = we are late, the next wait gets shorter)

start:
        cli
        xor     ax, ax
        mov     ds, ax
        mov     es, ax
        mov     ss, ax
        mov     sp, LOAD
        cld
        ; The header decode did four "add [bx+si],al"-style writes; with
        ; SeaBIOS' register state they all hit 0000:0000, the INT 0 vector.
        ; Re-point INT 0 at an iret of our own.
        xor     di, di
        mov     ax, int0
        stosw
        mov     [di], ds        ; segment 0
        sti

        ; Load the rest of the file (sectors 2..n) right behind sector 1.
        ; The generator makes the file exactly n*512 bytes, so the track
        ; length is n*512-22 and its second-lowest byte is 2n-1.
        mov     al, [TRKLEN + 2]
        shr     al, 1           ; al = n-1 sectors still to read
        mov     ah, 0x02
        mov     bx, LOAD + 0x200
        mov     cx, 0x0002      ; cylinder 0, sector 2
        mov     dh, 0           ; head 0; dl = boot drive, as the BIOS left it
        int     0x13

        ; Our clock: PIT channel 0 as a free-running 16-bit down counter.
        ; Mode 2 so it counts by one (BIOSes often leave it in mode 3, which
        ; counts by two); divisor 65536 keeps the BIOS' 18.2 Hz tick as is.
        ; Programming it restarts the count at 0, hence bp = 0.
        mov     al, 0x34
        out     0x43, al
        xor     ax, ax
        out     0x40, al
        out     0x40, al
        xor     bp, bp
        xor     di, di

        mov     si, TRACK

next:
        call    vlq             ; bx = delta time in ticks
        shr     bx, STEP_SHIFT
        push    dx
tempo_k equ $ + 1               ; the immediate below is patched by Set Tempo
        mov     ax, DEFAULT_K
        mul     bx              ; dx:ax = PIT counts for this delta
        add     di, ax
        adc     [debt_hi], dx
        pop     dx
        js      .event          ; already late: no waiting
.poll:
        mov     al, 0x00        ; latch counter 0
        out     0x43, al
        in      al, 0x40
        mov     ah, al
        in      al, 0x40
        xchg    al, ah          ; ax = counter now
        sub     bp, ax          ; counts since the last look (it counts down)
        sub     di, bp
        sbb     word [debt_hi], 0
        mov     bp, ax
        jns     .poll

.event:
        lodsb
        cmp     al, 0x80
        jae     .status
        dec     si              ; data byte: running status
        mov     al, ch
.status:
        mov     ch, al
        cmp     al, 0xF0
        jb      .channel

        ; --- meta (FF type len data) and sysex (F0/F7 len data) ---
        inc     al              ; FF -> 0
        jnz     .len            ; sysex: al is junk that is neither 2F nor 51
        lodsb                   ; meta type
.len:
        mov     dl, al
        call    vlq             ; bx = data length
        cmp     dl, 0x2F
        je      done            ; End of Track
        cmp     dl, 0x51
        jne     .skip
        ; Set Tempo tt tt tt (us per quarter note, big-endian)
        push    dx
        lodsw                   ; al = top byte, ah = middle byte
        xchg    al, ah
        xchg    ax, dx
        lodsb
        mov     ah, al
        mov     al, 0           ; dx:ax = tempo << 8
        add     ax, TEMPO_DIV / 2
        adc     dx, 0           ; round to nearest
        mov     bx, TEMPO_DIV
        div     bx              ; needs tempo < 0x800000 (generator enforces)
        mov     [tempo_k], ax   ; PIT counts per step from now on
        pop     dx
        jmp     short .next
.skip:
        add     si, bx
.next:
        jmp     next            ; short-jump trampoline for the code below

        ; --- channel messages ---
.channel:
        mov     ah, ch
        and     ah, 0xE0
        lodsb                   ; first data byte (key)
        cmp     ah, 0xC0
        je      .next           ; Cn / Dn carry one data byte only
        xchg    ax, bx          ; bl = key, bh = status & E0
        lodsb                   ; second data byte (velocity)
        cmp     bh, 0x80
        jne     .next           ; An Bn En: ignore
        test    ch, 0x10
        jz      .off            ; 8n
        test    al, al
        jz      .off            ; 9n with velocity 0
        ; note on
        mov     dh, bl
        xchg    ax, bx
        sub     al, 24          ; table starts at MIDI key 24 (C1)
        aam     12              ; ah = octave, al = semitone
        mov     cl, ah
        cbw
        xchg    ax, bx
        add     bx, bx
        mov     bx, [bx + divtab]
        shr     bx, cl          ; PIT divisor for this key
        mov     al, 0xB6        ; channel 2, lo/hi, mode 3 (square wave)
        out     0x43, al
        xchg    ax, bx
        out     0x42, al
        mov     al, ah
        out     0x42, al
        in      al, 0x61
        or      al, 0x03        ; gate + speaker data on
        jmp     short .port
.off:
        cmp     bl, dh
        jne     .next           ; not the key that is sounding
        in      al, 0x61
        and     al, 0xFC
.port:
        out     0x61, al
        jmp     .next

done:
        in      al, 0x61
        and     al, 0xFC
        out     0x61, al
.halt:
        hlt
        jmp     .halt

; read a variable-length quantity at [si] into bx (16 bits kept)
vlq:
        xor     bx, bx
.more:
        lodsb
        cbw                     ; ah = FF if the continuation bit is set
        and     al, 0x7F
        shl     bx, 7
        or      bl, al
        sahf                    ; SF = continuation bit
        js      .more
        ret

int0:
        iret

debt_hi dw      0

; PIT divisors for MIDI keys 24..35 (C1..B1); higher octaves shift right
; = round(1193182 / (440 * 2^((key-69)/12)));  tests/test_static.py re-derives them
divtab  dw      36485, 34437, 32505, 30680, 28958, 27333
        dw      25799, 24351, 22984, 21694, 20477, 19327
