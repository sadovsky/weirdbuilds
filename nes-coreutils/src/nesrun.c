/* nesrun: run a NES ROM as a Unix filter.
 *
 * A console with the television, the sound and the controllers taken out, and
 * a pipe soldered to the first addresses the NES leaves to the cartridge:
 *
 *   $4020 read   the next byte of standard input
 *   $4020 write  a byte to standard output
 *   $4021 read   bit 7  a byte is waiting (this read blocks until that is known)
 *                bit 6  input stopped because of an error, not at its end
 *                bit 5  standard input is a regular file
 *   $4021 write  a byte to standard error
 *   $4022 write  the exit status; the ROM then jumps to itself and we leave
 */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

enum { USAGE = 2, BROKEN = 70, NOT_FOR_US = 126 };

static const char MARK[] = "STDIO";         /* at $FFF0 in a ROM meant for this */

static uint8_t ram[2048], prg[32768];       /* a 16 KB PRG is mirrored */
static uint8_t in[65536], out[65536], err[256];
static uint8_t *ip = in, *ie = in, *op = out;
static size_t en;
static uint8_t status;                      /* $4021, bits 6 and 5 */
static int ended, wrote, timing;
static struct timespec began;
static const char *rom = "nesrun";

static void bus_write(uint16_t a, uint8_t v);
static uint8_t bus_read(uint16_t a);

/* PRG first: nearly everything the CPU reads is there */
#define RD(a)     ((a) & 0x8000 ? prg[(a) & 0x7FFF] : bus_read(a))
#define OP(a)     RD((uint16_t)(a))
#define WR(a, v)  bus_write(a, v)
#define ZP(a)     ram[(uint8_t)(a)]
#define ST(a)     ram[0x100 | (uint8_t)(a)]
#include "cpu.h"

static struct cpu cpu;

static _Noreturn void die(int code, const char *what)
{
    fprintf(stderr, "nesrun: %s: %s\n", rom, what);
    exit(code);
}

static void put(int fd, const uint8_t *p, size_t n)
{
    while (n) {
        ssize_t k = write(fd, p, n);
        if (k < 0 && errno == EINTR)
            continue;
        if (k < 0) {
            if (fd == 1)
                die(1, strerror(errno));
            return;
        }
        p += k;
        n -= k;
    }
}

static void flush(void)
{
    uint8_t *end = op;
    op = out;
    wrote |= end != out;
    put(1, out, end - out);
}

/* Nothing left to hand out: let the reader downstream have what we made, then wait. */
static void fill(void)
{
    ssize_t k;
    flush();
    do
        k = read(0, in, sizeof in);
    while (k < 0 && errno == EINTR);
    if (k <= 0) {
        ended = 1;                          /* a terminal's ^D counts once */
        if (k < 0)
            status |= 0x40;
        k = 0;
    }
    ip = in;
    ie = in + k;
}

static _Noreturn void finish(int code)
{
    flush();
    if (wrote && close(1))
        die(1, strerror(errno));
    put(2, err, en);
    if (timing) {
        struct timespec now;
        clock_gettime(CLOCK_MONOTONIC, &now);
        fprintf(stderr, "nesrun: %s: %llu instructions, %llu cycles: "
                "%.3f s on a real NES, %.3f s here\n", rom,
                (unsigned long long)cpu.ins, (unsigned long long)cpu.cyc,
                cpu.cyc / 1789773.0,
                now.tv_sec - began.tv_sec + (now.tv_nsec - began.tv_nsec) / 1e9);
    }
    exit(code);
}

static uint8_t bus_read(uint16_t a)
{
    if (a == 0x4021) {
        if (ip == ie && !ended)
            fill();
        return status | (ip != ie) << 7;
    }
    if (a == 0x4020)
        return ip != ie ? *ip++ : 0;
    if (a < 0x2000)
        return ram[a & 0x7FF];
    if (a >= 0x8000)
        return prg[a & 0x7FFF];
    return a >> 8;                          /* nobody drives the bus */
}

static int exit_code = -1;

static void bus_write(uint16_t a, uint8_t v)
{
    if (a < 0x2000)
        ram[a & 0x7FF] = v;
    else if (a == 0x4020) {
        *op++ = v;
        if (op == out + sizeof out)
            flush();
    } else if (a == 0x4021) {
        err[en++] = v;
        if (v == '\n' || en == sizeof err) {
            put(2, err, en);
            en = 0;
        }
    } else if (a == 0x4022)
        exit_code = v;
}

static void load(const char *path)
{
    uint8_t head[16];
    size_t size;
    FILE *f = fopen(path, "rb");

    if (!f)
        die(errno == ENOENT ? 127 : NOT_FOR_US, strerror(errno));
    if (fread(head, 1, 16, f) != 16 || memcmp(head, "NES\x1A", 4))
        die(NOT_FOR_US, "not an NES ROM");
    size = head[4] * 16384;
    if (head[6] & 0xF4 || head[7] & 0xF0 || (size != 16384 && size != 32768))
        die(NOT_FOR_US, "only mapper 0 cartridges fit");
    if (fread(prg, 1, size, f) != size)
        die(NOT_FOR_US, "the ROM is cut short");
    fclose(f);
    if (size == 16384)
        memcpy(prg + size, prg, size);
    if (memcmp(prg + 0x7FF0, MARK, sizeof MARK - 1))
        die(NOT_FOR_US, "this ROM has no pipe ports (a game? open it in an emulator)");
}

int main(int argc, char **argv)
{
    const char *slash;
    struct stat sb;
    int fd, i = 1;

    /* If a standard descriptor is closed, the ROM file would open as it. Fill
     * the hole with something that fails when it is used. */
    for (fd = 0; fd < 3; fd++)
        if (fcntl(fd, F_GETFD) < 0 && open("/dev/null", fd ? O_RDONLY : O_WRONLY) != fd)
            return 1;

    timing = getenv("NESRUN_TIME") != NULL;
    if (i < argc && !strcmp(argv[i], "-t"))
        timing = i++;
    if (i >= argc) {
        fputs("usage: nesrun [-t] rom.nes < input > output\n", stderr);
        return USAGE;
    }
    slash = strrchr(argv[i], '/');
    rom = slash ? slash + 1 : argv[i];
    load(argv[i]);
    if (i + 1 < argc)
        die(USAGE, "takes no options or file names, only standard input (try < file)");

    if (!fstat(0, &sb) && S_ISREG(sb.st_mode))
        status = 0x20;
    clock_gettime(CLOCK_MONOTONIC, &began);
    cpu.pc = prg[0x7FFC] | prg[0x7FFD] << 8;
    cpu.s = 0xFD;
    cpu.p = 0x34;
    cpu.cyc = 7;

    switch (cpu_run(&cpu, 0)) {
    case CPU_ILLEGAL:
        flush();
        fprintf(stderr, "nesrun: %s: opcode $%02X at $%04X\n", rom, OP(cpu.pc), cpu.pc);
        return BROKEN;
    default:
        if (exit_code >= 0)
            finish(exit_code);
        flush();
        fprintf(stderr, "nesrun: %s: stuck at $%04X\n", rom, cpu.pc);
        return BROKEN;
    }
}
