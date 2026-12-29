#include <stdexcept>
#include <string>

int fail_runtime(int x);

int main() {
    try {
        fail_runtime(1);
    } catch (const std::runtime_error &e) {
        return std::string(e.what()) == "ok" ? 0 : 1;
    }
    return 1;
}
