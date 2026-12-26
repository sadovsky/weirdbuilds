/* emu_dump.c - run the ROM in a second emulator and dump what it did.
 *
 *   emu_dump ROM dmg|cgb BOOT_ROM|- HDRAWN_ADDR OUT GENERATION...
 *
 * For each generation: run until the byte at HDRAWN_ADDR equals it, give the
 * screen two more frames, then append to OUT
 *     4096 bytes of $C000 (cells), 8192 bytes of $8000 (video memory, bank 0),
 *     160*144*3 bytes of RGB picture.
 * Built once against SameBoy (-DUSE_SAMEBOY) and once against mGBA; see the
 * Makefile. tests/test_other_emulators.py checks the dumps.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint32_t screen[256 * 224];

#ifdef USE_SAMEBOY
#include <gb.h>
static GB_gameboy_t gb;
static uint32_t rgb(GB_gameboy_t *g, uint8_t r, uint8_t gr, uint8_t b) { (void) g; return r | gr << 8 | b << 16; }
static void start(const char *rom, int cgb, const char *boot) {
    GB_init(&gb, cgb ? GB_MODEL_CGB_E : GB_MODEL_DMG_B);
    if (GB_load_boot_rom(&gb, boot) || GB_load_rom(&gb, rom)) exit(1);
    GB_set_rgb_encode_callback(&gb, rgb);
    GB_set_color_correction_mode(&gb, GB_COLOR_CORRECTION_DISABLED);
    GB_set_pixels_output(&gb, screen);
}
static uint8_t peek(uint16_t a) { return GB_safe_read_memory(&gb, a); }
static void frame(void) { GB_run_frame(&gb); }
static int booting(void) { return peek(0xFF50) == 0xFE; }
static const uint8_t *vram(void) { size_t n; uint16_t b; return GB_get_direct_access(&gb, GB_DIRECT_ACCESS_VRAM, &n, &b); }
static const int stride = 160;
#else
#include <mgba/core/core.h>
#include <mgba/internal/gb/gb.h>
static struct mCore *core;
static void start(const char *rom, int cgb, const char *boot) {
    (void) boot;
    core = mCoreFind(rom);
    if (!core) exit(1);
    core->init(core);
    mCoreInitConfig(core, NULL);
    mCoreConfigSetDefaultValue(&core->config, "gb.model", cgb ? "CGB" : "DMG");
    mCoreConfigSetDefaultValue(&core->config, "cgb.model", cgb ? "CGB" : "DMG");
    mCoreConfigSetDefaultValue(&core->config, "cgb.hybridModel", cgb ? "CGB" : "DMG");
    mCoreLoadConfig(core);
    core->setVideoBuffer(core, (color_t *) screen, 256);
    if (!mCoreLoadFile(core, rom)) exit(1);
    core->reset(core);
}
static void frame(void) { core->runFrame(core); }
static uint8_t peek(uint16_t a) { return core->busRead8(core, a); }
static int booting(void) { return 0; }
static const uint8_t *vram(void) { return ((struct GB *) core->board)->video.vram; }
static const int stride = 256;
#endif

int main(int argc, char **argv) {
    if (argc < 7) { fprintf(stderr, "usage: %s ROM dmg|cgb BOOT|- HDRAWN OUT GEN...\n", argv[0]); return 2; }
    start(argv[1], !strcmp(argv[2], "cgb"), argv[3]);
    uint16_t drawn = strtoul(argv[4], NULL, 16);
    FILE *out = fopen(argv[5], "wb");
    if (!out) { perror(argv[5]); return 1; }
    while (booting()) frame();
    frame();                                    /* the ROM clears its variables */
    for (int i = 6; i < argc; i++) {
        int want = atoi(argv[i]), n = 0;
        while (peek(drawn) != want) {
            frame();
            if (++n > 6000) { fprintf(stderr, "generation %d never came\n", want); return 1; }
        }
        frame(); frame();
        for (int a = 0; a < 4096; a++) fputc(peek(0xC000 + a), out);
        fwrite(vram(), 1, 8192, out);
        for (int y = 0; y < 144; y++)
            for (int x = 0; x < 160; x++) {
                uint32_t c = screen[y * stride + x];
                fputc(c & 255, out); fputc(c >> 8 & 255, out); fputc(c >> 16 & 255, out);
            }
    }
    return fclose(out) != 0;
}
