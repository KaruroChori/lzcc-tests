#include "common.hpp"
#include <cstdio>

namespace app {
int Counter::total = 0;

Counter::Counter(int x) : v(x) { ++total; }
Counter::~Counter() { --total; }
int Counter::add(int x) { return v += x; }
int Counter::add(double x) { return v += int(x); }
int helper(int x) { return twice(x) + addt(1, 2); }

Small make_small(int x) { return {x, x + 1}; }
Big make_big(int x) {
    Big b{};
    for (int i = 0; i < 5; ++i) b.v[i] = x + i;
    return b;
}
Big pass_big(Big b, int x) {
    for (long& v : b.v) v += x;
    return b;
}
long use_big(const Big& b) {
    long s = 0;
    for (long v : b.v) s += v;
    return s;
}
std::string join(const std::string& a, const std::string& b) { return a + ":" + b; }
std::vector<int> make_vec(int n) {
    std::vector<int> v;
    for (int i = 0; i < n; ++i) v.push_back(i * i);
    return v;
}
int overloaded(int x) { return x + 1; }
int overloaded(const std::string& s) { return int(s.size()) + 2; }

int target(int x) { return x + 10; }
Ops ops{target};
int apply(int (*f)(int), int x) { return f(x); }

Base::~Base() {}
int Base::kind() const { return 1; }
int Derived::kind() const { return 2; }
int poly(const Base& b) { return b.kind() + inline_var; }

struct Init {
    Init() { std::puts("init"); }
    ~Init() { std::puts("fini"); }
} init;
}
int global_external = 9;
