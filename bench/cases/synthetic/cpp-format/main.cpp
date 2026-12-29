#include <algorithm>
#include <format>
#include <numeric>
#include <string>
#include <vector>

int main() {
    std::vector<int> numbers;
    for (int i = 1; i <= 64; ++i) numbers.push_back(i * i % 97);
    std::sort(numbers.begin(), numbers.end());
    int sum = std::accumulate(numbers.begin(), numbers.end(), 0);
    std::string text = std::format("format {} {:05d} {}\n", 7, sum, "ok");
    std::fwrite(text.data(), 1, text.size(), stdout);
    return 0;
}
