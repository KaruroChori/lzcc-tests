#include <stdexcept>

int fail_runtime(int x) {
    if (x) throw std::runtime_error("ok");
    return 0;
}
