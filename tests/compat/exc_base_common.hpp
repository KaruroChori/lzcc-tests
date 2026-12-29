#pragma once

struct BaseErr {
    int code;
};

struct DerivedErr : BaseErr {
    int extra;
};

int fail_base(int x);
