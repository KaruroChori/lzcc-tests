#pragma once
#include <string>
#include <vector>

namespace app {
struct Small { int a, b; };
struct Big { long v[5]; };

Small make_small(int x);
Big make_big(int x);
Big pass_big(Big b, int x);
long use_big(const Big& b);
std::string join(const std::string& a, const std::string& b);
std::vector<int> make_vec(int n);
int overloaded(int x);
int overloaded(const std::string& s);

struct Counter {
    static int total;
    static constexpr int k = 5;
    int v;
    Counter(int x);
    ~Counter();
    int add(int x);
    int add(double x);
    int inline_method() const { return v + k; }
};
int helper(int x);
inline int twice(int x) { return x * 2; }
template <class T> T addt(T a, T b) { return a + b; }
inline int inline_var = 41;

struct Ops;
int target(int x);
int apply(int (*f)(int), int x);
struct Ops { int (*fn)(int); };
extern Ops ops;

struct Base {
    virtual ~Base();
    virtual int kind() const;
};
struct Derived : Base {
    int kind() const override;
};
int poly(const Base& b);
}
extern int global_external;
