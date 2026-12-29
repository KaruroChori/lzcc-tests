#include <cstdio>
#include <string>

namespace plug {
struct Life {
    Life() { std::puts("plugin init"); }
    ~Life() { std::puts("plugin fini"); }
} life;
int answer(int x) { return x * 7; }
std::string greet(const std::string& n) { return "hi " + n; }
}
