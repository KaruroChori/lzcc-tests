int host_callback_target(int x) {
    return x + 7;
}

int host_callback_call(int (*fn)(int), int x) {
    return fn(x);
}
