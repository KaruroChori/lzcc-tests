#pragma once

namespace static_app {
struct Base {
    int x;
};

struct Derived : Base {
    int y;
};

int base_value(const Base &b);
int derived_value(const Derived &d);
}
