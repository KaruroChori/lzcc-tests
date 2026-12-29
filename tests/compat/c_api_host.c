#include <stdio.h>

int api_add(int a, int b);
int api_call(int (*fn)(int), int x);

static int host_twice(int x) { return x * 2; }

int main(void) {
    int r = api_add(2, 3) + api_call(host_twice, 4);
    printf("r=%d\n", r);
    return r == 13 ? 0 : 1;
}
