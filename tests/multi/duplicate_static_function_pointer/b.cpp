static int value() { return 2; }
static int invoke(void*) { return value(); }

int first();

int main() {
    int (*f)(void*) = invoke;
    return first() + f(0) != 3;
}
