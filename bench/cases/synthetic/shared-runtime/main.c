#include <stdio.h>

extern int shared_compute(int value);

int main(void) {
    printf("shared-runtime %d\n", shared_compute(14));
    return 0;
}
