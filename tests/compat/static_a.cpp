#include "static_common.hpp"

namespace static_app {
int base_value(const Base &b) { return b.x; }
int derived_value(const Derived &d) { return d.x + d.y; }
}
