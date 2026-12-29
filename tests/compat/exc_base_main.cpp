#include "exc_base_common.hpp"

int main() {
    try {
        fail_base(1);
    } catch (const BaseErr &e) {
        return e.code == 42 ? 0 : 2;
    }
    return 1;
}
