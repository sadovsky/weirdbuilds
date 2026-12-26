; The mark that says "this ROM reads a pipe", and the CPU's three vectors.
.org $FFF0
.byte "STDIO"
.org $FFFA
.word halt, reset, halt
