#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

template <class T>
T fold_pair(const T& a, const T& b) {
    return static_cast<T>(a * 3 + b * 5);
}

template <class T, std::size_t N>
T fold_all(const std::array<T, N>& values) {
    T acc = T{1};
    for (const T& value : values) acc = fold_pair(acc, value);
    return acc;
}

int main() {
    std::array<std::uint64_t, 10> values{};
    for (std::size_t i = 0; i < values.size(); ++i) values[i] = static_cast<std::uint64_t>(i * i + 1);
    std::vector<std::uint64_t> sorted(values.begin(), values.end());
    std::sort(sorted.begin(), sorted.end(), [](auto a, auto b) { return a > b; });
    std::string label = "templates";
    label += ":";
    label += std::to_string(sorted.front());
    auto result = fold_all(values);
    std::printf("%s %llu\n", label.c_str(), static_cast<unsigned long long>(result));
    return 0;
}
