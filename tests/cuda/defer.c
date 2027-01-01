#include <stddefer.h>
#include <stdio.h>

int main(void) {
    int value = 0;
    {
        defer value = 42;
    }
    printf("%d\n", value);
    return value == 42 ? 0 : 1;
}
