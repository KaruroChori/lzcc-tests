#include "exc_common.hpp"
#include <stdexcept>

int main() {
    try {
        fail_int(1);
        return 1;
    } catch (int x) {
        if (x != 7) return 2;
    }
    try {
        fail_obj(1);
        return 3;
    } catch (const ObjErr& e) {
        if (e.code != 42) return 4;
    }
    try {
        fail_ptr(1);
        return 5;
    } catch (int* p) {
        if (!p || *p != 9) return 6;
    }
    try {
        fail_rethrow(1);
        return 7;
    } catch (int x) {
        if (x != 11) return 8;
    }
    try {
        fail_runtime(1);
        return 9;
    } catch (const std::runtime_error& e) {
        if (std::string(e.what()) != "boom") return 10;
    }
    return 0;
}
