extern "C" int host_callback_target(int);
extern "C" int host_callback_call(int (*fn)(int), int);

int main() {
    return host_callback_call(host_callback_target, 5) == 12 ? 0 : 1;
}
