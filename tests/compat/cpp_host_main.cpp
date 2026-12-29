#include <cstdio>

namespace hostabi {
int value(int x);
}

int main() {
    std::printf("%d\n", hostabi::value(4));
    return 0;
}
