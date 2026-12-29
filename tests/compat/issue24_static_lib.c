struct S {
    int (*cb)(int);
};

static int twice(int x) { return 2 * x; }
static struct S initial = {twice};

void fill(struct S *s) { *s = initial; }
