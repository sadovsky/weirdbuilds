/* mgba_check.c - boot a file in mGBA (libmgba) headless as a second-opinion emulator.
 *
 *   mgba_check FILE FRAMES AUDIO_OUT|- [HEXADDR...]
 *
 * Runs FRAMES frames, optionally writes the audio (mono, signed 16-bit LE,
 * 22050 Hz, left+right averaged) to AUDIO_OUT, then prints one line per
 * address: "ADDR=VALUE" (hex) read from the Game Boy bus, plus "platform=..."
 * and "pc=....". Build: cc -o mgba_check mgba_check.c -lmgba
 */
#include <mgba/core/core.h>
#include <mgba/core/blip_buf.h>
#include <mgba/core/log.h>
#include <mgba/gb/core.h>
#include <mgba/internal/sm83/sm83.h>
#include <mgba/internal/gb/gb.h>
#include <stdio.h>
#include <stdlib.h>

#define RATE 22050
#define CHUNK 4096

int main(int argc, char** argv) {
	if (argc < 4) {
		fprintf(stderr, "usage: %s FILE FRAMES AUDIO_OUT|- [HEXADDR...]\n", argv[0]);
		return 2;
	}
	struct mCore* core = mCoreFind(argv[1]);
	if (!core) {
		fprintf(stderr, "mGBA does not recognise %s as a ROM\n", argv[1]);
		return 1;
	}
	core->init(core);
	mCoreInitConfig(core, NULL);
	unsigned w, h;
	core->desiredVideoDimensions(core, &w, &h);
	color_t* video = calloc(w * h, sizeof(color_t));
	core->setVideoBuffer(core, video, w);
	core->setAudioBufferSize(core, CHUNK);
	if (!mCoreLoadFile(core, argv[1])) {
		fprintf(stderr, "mGBA failed to load %s\n", argv[1]);
		return 1;
	}
	blip_set_rates(core->getAudioChannel(core, 0), core->frequency(core), RATE);
	blip_set_rates(core->getAudioChannel(core, 1), core->frequency(core), RATE);
	core->reset(core);

	FILE* out = NULL;
	if (argv[3][0] != '-' || argv[3][1]) {
		out = fopen(argv[3], "wb");
		if (!out) { perror(argv[3]); return 1; }
	}
	int frames = atoi(argv[2]);
	static int16_t l[CHUNK], r[CHUNK], m[CHUNK];
	for (int f = 0; f < frames; ++f) {
		core->runFrame(core);
		blip_t* bl = core->getAudioChannel(core, 0);
		blip_t* br = core->getAudioChannel(core, 1);
		int n;
		while ((n = blip_samples_avail(bl)) > 0) {
			if (n > CHUNK) n = CHUNK;
			blip_read_samples(bl, l, n, 0);
			blip_read_samples(br, r, n, 0);
			for (int i = 0; i < n; ++i) m[i] = (int16_t) (((int) l[i] + r[i]) / 2);
			if (out) fwrite(m, sizeof(int16_t), n, out);
		}
	}
	if (out) fclose(out);

	printf("platform=%s\n", core->platform(core) == mPLATFORM_GB ? "GB" : "other");
	struct GB* gb = core->board;
	printf("pc=%04X\n", gb->cpu->pc);
	for (int i = 4; i < argc; ++i) {
		unsigned addr = strtoul(argv[i], NULL, 16);
		printf("%04X=%02X\n", addr, core->busRead8(core, addr));
	}
	return 0;
}
