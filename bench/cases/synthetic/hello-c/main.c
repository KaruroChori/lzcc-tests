#include <stdio.h>

int main(void) {
    static const int values[] = {6 * 7, 10 + 5, 3 * 3};
    int total = 0;
    for (unsigned i = 0; i < sizeof(values) / sizeof(values[0]); ++i) total += values[i];
    printf("hello-c %d\n", total);
    return 0;
}
