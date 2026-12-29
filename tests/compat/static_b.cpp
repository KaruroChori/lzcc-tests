#include "static_common.hpp"

int main() {
    static_app::Derived d;
    d.x = 3;
    d.y = 7;
    static_app::Base b = d;
    return static_app::base_value(b) == 3 && static_app::derived_value(d) == 10 ? 0 : 1;
}
