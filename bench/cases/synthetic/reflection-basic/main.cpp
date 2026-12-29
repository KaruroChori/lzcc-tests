#include <meta>
#include <cstdio>
struct Point { int x; int y; };
enum class Color { Red, Green, Blue };
consteval unsigned long count_members() {
    return std::meta::nonstatic_data_members_of(^^Point, std::meta::access_context::unchecked()).size();
}
consteval unsigned long count_enums() {
    return std::meta::enumerators_of(^^Color).size();
}
consteval int first_checks() {
    auto members = std::meta::nonstatic_data_members_of(^^Point, std::meta::access_context::unchecked());
    auto first = members[0];
    int out = 0;
    if (std::meta::is_same_type(std::meta::type_of(first), std::meta::type_of(^^Point::x))) out |= 1;
    if (std::meta::is_integral_type(std::meta::type_of(first))) out |= 2;
    if (std::meta::identifier_of(first).size() == 1) out |= 4;
    return out;
}
int main() {
    int expanded = 0;
    template for (constexpr auto member : std::define_static_array(std::meta::nonstatic_data_members_of(^^Point, std::meta::access_context::unchecked()))) {
        (void)member;
        ++expanded;
    }
    std::printf("reflection %lu %lu %d %d\n", count_members(), count_enums(), first_checks(), expanded);
    return 0;
}
