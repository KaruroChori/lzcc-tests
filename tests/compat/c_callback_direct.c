int call_cb(int (*fn)(int), int x);
void store_cb(int (*fn)(int));
int invoke_stored(int x);

static int twice(int x) { return x * 2; }

int main(void) {
    if (call_cb(twice, 21) != 42) return 1;
    store_cb(twice);
    if (invoke_stored(21) != 42) return 2;
    return 0;
}
