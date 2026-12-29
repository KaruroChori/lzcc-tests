#include <stdio.h>
#include <stdlib.h>

static int cmp(const void *a, const void *b) {
    int x = *(const int *)a, y = *(const int *)b;
    return x < y ? -1 : x > y ? 1 : 0;
}

int main(void) {
    int v[4] = {4, 1, 3, 2};
    qsort(v, 4, sizeof(int), cmp);
    printf("%d %d %d %d\n", v[0], v[1], v[2], v[3]);
    return v[0] == 1 && v[3] == 4 ? 0 : 1;
}
