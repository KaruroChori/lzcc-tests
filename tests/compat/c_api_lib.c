int api_add(int a, int b) { return a + b; }

int api_call(int (*fn)(int), int x) { return fn(x); }
