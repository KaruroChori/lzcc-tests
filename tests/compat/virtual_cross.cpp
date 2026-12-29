struct A {
    virtual ~A() {}
    virtual int f() { return 0; }
};

struct B : A {
    int f() override { return 1; }
};

int call_virtual(A *a) { return a->f(); }
