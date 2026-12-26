#!/usr/bin/env python3
"""Draw the editor's 8 KB CHR ROM: an original 5x7 ASCII font and a cursor.

Each glyph is seven rows of five pixels, one base-32 digit per row.
"""
import sys

FONT = dict(zip((chr(c) for c in range(0x20, 0x7F)), """
0000000 4444404 AAA0000 AAVAVAA 4FKE5U4 OP248J3 CIK8LID 4480000 2488842 8422248 04LEL40 044V440
0000C48 000V000 00000CC 01248G0 EHJLPHE 4C4444E EH1248V V2421HE 26AIV22 VGU11HE 68GUHHE V124888
EHHEHHE EHHF12C 0CC0CC0 0CC0C48 248G842 00V0V00 8421248 EH12404 EH1DLLE EHHVHHH UHHUHHU EHGGGHE
SIHHHIS VGGUGGV VGGUGGG EHGNHHF HHHVHHH E44444E 72222IC HIKOKIH GGGGGGV HRLLHHH HHPLJHH EHHHHHE
UHHUGGG EHHHLID UHHUKIH FGGE11U V444444 HHHHHHE HHHHHA4 HHHLLLA HHA4AHH HHHA444 V1248GV E88888E
0G84210 E22222E 4AH0000 000000V 8420000 00E1FHF GGMPHHU 00EGGHE 11DJHHF 00EHVGE 698S888 0FHHF1E
GGMPHHH 40C444E 20622IC GGIKOKI C44444E 00QLLHH 00MPHHH 00EHHHE 00UHUGG 00DJF11 00MPGGG 00EGE1U
88S8896 00HHHJD 00HHHA4 00HHLLA 00HA4AH 00HHF1E 00V248V 2448442 4444444 8442448 08L2000
""".split()))


def main(path):
    tiles = bytearray(8192)

    def put(tile, rows):
        tiles[tile * 16:tile * 16 + 8] = bytes(rows)

    for ch, digits in FONT.items():
        put(ord(ch), [int(d, 32) << 2 for d in digits] + [0])
    put(1, [0, 0, 0, 0x18, 0x18, 0, 0, 0])      # any byte that isn't printable ASCII
    put(2, [0, 0, 0, 0, 0, 0, 0, 0xFF])         # cursor
    with open(path, "wb") as f:
        f.write(tiles)


if __name__ == "__main__":
    assert len(FONT) == 95
    main(sys.argv[1])
