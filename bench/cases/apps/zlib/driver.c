#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "zlib.h"

int main(void) {
    static unsigned char input[4096];
    static unsigned char compressed[6144];
    static unsigned char output[4096];
    for (unsigned i = 0; i < sizeof(input); ++i)
        input[i] = (unsigned char)((i * 37u + i / 7u + (i >> 3)) % 251u);

    uLongf compressed_len = (uLongf)sizeof(compressed);
    int rc = compress2(compressed, &compressed_len, input, (uLong)sizeof(input), 6);
    if (rc != Z_OK) return 2;

    uLongf output_len = (uLongf)sizeof(output);
    rc = uncompress(output, &output_len, compressed, compressed_len);
    if (rc != Z_OK) return 3;
    if (output_len != (uLongf)sizeof(input) || memcmp(input, output, sizeof(input)) != 0) return 4;

    uLong crc = crc32(0L, Z_NULL, 0);
    crc = crc32(crc, input, (uInt)sizeof(input));
    uLong adler = adler32(0L, Z_NULL, 0);
    adler = adler32(adler, input, (uInt)sizeof(input));
    printf("zlib %lu %lu %lu\n", (unsigned long)compressed_len, (unsigned long)crc,
           (unsigned long)adler);
    return 0;
}
