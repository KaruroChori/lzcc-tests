#include <cstdio>
#include <cstdarg>

static int format(char *buf, unsigned long n, const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int r = vsnprintf(buf, n, fmt, ap);
    va_end(ap);
    return r;
}

int main() {
    char buf[64];
    int r = format(buf, sizeof(buf), "cb=%d %s %08X", 42, "ok", 0x12u);
    std::printf("r=%d %s\n", r, buf);
    return r == 17 ? 0 : 1;
}
