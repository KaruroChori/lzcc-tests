#include <cstdio>
#include <string>

#include <nlohmann/json.hpp>

int main() {
    nlohmann::json value = {
        {"a", "x"},
        {"b", {1, 2, 3}},
        {"c", {{"flag", true}, {"n", 4.5}}},
    };
    std::string encoded = value.dump();
    nlohmann::json decoded = nlohmann::json::parse(encoded);
    std::string canonical = decoded.dump();
    std::printf("%s\n", canonical.c_str());
    return 0;
}
