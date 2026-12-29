#include <stdio.h>

int main(void) {
    int total = 0;
    for (int i = 1; i <= 6; ++i) total += i * 2;
    printf("static-libftlc %d\n", total);
    return 0;
}
