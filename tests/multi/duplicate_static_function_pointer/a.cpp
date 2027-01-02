static int value() { return 1; }
static int invoke(void*) { return value(); }

int first() {
    int (*f)(void*) = invoke;
    return f(0);
}
