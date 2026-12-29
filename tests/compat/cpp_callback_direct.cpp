extern "C" int call_cb(int (*fn)(int), int x);
extern "C" void store_cb(int (*fn)(int));
extern "C" int invoke_stored(int x);

static int twice(int x) { return x * 2; }

int main() {
    if (call_cb(twice, 21) != 42) return 1;
    store_cb(twice);
    return invoke_stored(21) == 42 ? 0 : 2;
}
