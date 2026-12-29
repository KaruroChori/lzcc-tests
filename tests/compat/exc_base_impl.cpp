#include "exc_base_common.hpp"

int fail_base(int x) {
    if (x) throw DerivedErr{{42}, 7};
    return 0;
}
