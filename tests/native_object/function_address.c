#include <stdio.h>
#include <unistd.h>

extern int native_address_target(int value);

typedef int (*target_fn)(int);
typedef int (*unlink_fn)(const char *);

static target_fn imported_address = native_address_target;
static unlink_fn runtime_address = unlink;

static struct target_entry {
    const char *name;
    target_fn fn;
} target_table[] = {
    {"native_address_target", native_address_target},
};

static struct syscall_entry {
    const char *name;
    unlink_fn fn;
} syscall_table[] = {
    {"unlink", unlink},
};

int main(void) {
    if (target_table[0].fn != imported_address) return 1;
    if (syscall_table[0].fn != runtime_address) return 2;
    if (target_table[0].fn(35) != 42) return 3;
    if (runtime_address("/this/path/should/not/exist/lzcc-native-address-test") != -1) return 4;
    puts("function address: passed");
    return 0;
}
