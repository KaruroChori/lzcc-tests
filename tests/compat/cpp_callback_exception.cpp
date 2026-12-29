#include <stdexcept>
#include <cstdio>

extern "C" int call_cb(int (*fn)(int), int x);

static int boom(int) { throw std::runtime_error("x"); }

int main() {
    int r = -99;
    try {
        r = call_cb(boom, 1);
        std::printf("returned %d\n", r);
    } catch (...) {
        std::printf("caught\n");
        return 7;
    }
    return 0;
}
