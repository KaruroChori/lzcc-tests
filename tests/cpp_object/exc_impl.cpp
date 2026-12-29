#include "exc_common.hpp"
#include <stdexcept>

int fail_int(int x) {
    if (x) throw 7;
    return 0;
}

int fail_obj(int x) {
    if (x) throw ObjErr{42};
    return 0;
}

int fail_ptr(int x) {
    static int v = 9;
    if (x) throw &v;
    return 0;
}

int fail_rethrow(int x) {
    try {
        if (x) throw 11;
    } catch (...) {
        throw;
    }
    return 0;
}

int fail_runtime(int x) {
    if (x) throw std::runtime_error("boom");
    return 0;
}
