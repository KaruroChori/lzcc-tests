#include <stdio.h>

extern int dynamic_compute(int value);

int main(void) {
    printf("rpath-dynamic %d\n", dynamic_compute(9));
    return 0;
}
