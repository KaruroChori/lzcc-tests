static int (*stored_cb)(int);

int call_cb(int (*fn)(int), int x) { return fn(x); }

void store_cb(int (*fn)(int)) { stored_cb = fn; }

int invoke_stored(int x) { return stored_cb ? stored_cb(x) : -1; }
