#include "common.hpp"
#include <cstdio>
#include <typeinfo>

int main() {
    app::Small s = app::make_small(4);
    app::Big b = app::make_big(10);
    app::Big c = app::pass_big(b, 3);
    long sum = app::use_big(c);
    std::string j = app::join("ab", "cd");
    std::vector<int> v = app::make_vec(5);
    int over = app::overloaded(3) + app::overloaded(std::string("xyz"));

    int counter = 0, counter_total = 0;
    {
        app::Counter cnt(5);
        counter = cnt.add(2) + cnt.add(1.5) + cnt.inline_method();
    }
    counter_total = app::Counter::total;
    int calls = app::helper(3) + app::addt(4, 5) + app::twice(6);

    app::Derived d;
    int ids = app::poly(d);
    int rtti = (typeid(d) == typeid(app::Derived)) && (typeid(d) != typeid(app::Base));
    int dyn = dynamic_cast<app::Base*>(&d) ? 1 : 0;

    int fp = app::ops.fn(5) + app::apply(app::target, 7);
    int r = s.a + s.b + sum + int(j.size()) + int(v[4]) + over + counter + calls + ids
        + rtti + dyn + fp + app::inline_var + global_external + app::Counter::k;
    std::printf("r=%d sum=%ld counter=%d fp=%d\n", r, sum, counter_total, fp);
    return r == 304 && sum == 75 && counter_total == 0 && fp == 32 ? 0 : 1;
}
