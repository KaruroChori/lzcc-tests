#include <cstdio>
#include <string>

namespace plug {
int answer(int x);
std::string greet(const std::string& n);
}
int main() {
    std::string s = plug::greet("lu");
    int r = plug::answer(6);
    std::printf("r=%d s=%s\n", r, s.c_str());
    return r == 42 && s == "hi lu" ? 0 : 1;
}
