#include <cstdio>
#include <meta>

struct S { int a; };

int main() {
    constexpr auto m = ^^S;
    std::printf("%d\n", int(std::meta::is_type(m)));
    return 0;
}
