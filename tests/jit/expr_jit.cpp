#include "lzcc/compile.hpp"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <sys/mman.h>
#include <unistd.h>
#include <utility>

namespace {

struct Node {
    virtual ~Node() = default;
    virtual double eval(double x, double y) const = 0;
    virtual void emit(std::string& out) const = 0;
};

using NodePtr = std::unique_ptr<Node>;

struct Number : Node {
    double value;
    explicit Number(double v) : value(v) {}
    double eval(double, double) const override { return value; }
    void emit(std::string& out) const override {
        char buf[48];
        std::snprintf(buf, sizeof buf, "%.17g", value);
        std::string text(buf);
        if (text.find_first_of(".eE") == std::string::npos) text += ".0";
        out += text;
    }
};

struct Variable : Node {
    bool is_y;
    explicit Variable(bool y) : is_y(y) {}
    double eval(double x, double y) const override { return is_y ? y : x; }
    void emit(std::string& out) const override { out += is_y ? 'y' : 'x'; }
};

struct Negate : Node {
    NodePtr inner;
    explicit Negate(NodePtr p) : inner(std::move(p)) {}
    double eval(double x, double y) const override { return -inner->eval(x, y); }
    void emit(std::string& out) const override {
        out += "(-(";
        inner->emit(out);
        out += "))";
    }
};

struct Binary : Node {
    char op;
    NodePtr lhs, rhs;
    Binary(char o, NodePtr a, NodePtr b) : op(o), lhs(std::move(a)), rhs(std::move(b)) {}
    double eval(double x, double y) const override {
        double a = lhs->eval(x, y), b = rhs->eval(x, y);
        switch (op) {
            case '+': return a + b;
            case '-': return a - b;
            case '*': return a * b;
            default: return a / b;
        }
    }
    void emit(std::string& out) const override {
        out += '(';
        lhs->emit(out);
        out += ' ';
        out += op;
        out += ' ';
        rhs->emit(out);
        out += ')';
    }
};

struct Select : Node {
    NodePtr lhs, rhs, yes, no;
    Select(NodePtr l, NodePtr r, NodePtr a, NodePtr b)
        : lhs(std::move(l)), rhs(std::move(r)), yes(std::move(a)), no(std::move(b)) {}
    double eval(double x, double y) const override {
        return lhs->eval(x, y) > rhs->eval(x, y) ? yes->eval(x, y) : no->eval(x, y);
    }
    void emit(std::string& out) const override {
        out += "((";
        lhs->emit(out);
        out += ") > (";
        rhs->emit(out);
        out += ") ? (";
        yes->emit(out);
        out += ") : (";
        no->emit(out);
        out += "))";
    }
};

class Parser {
   public:
    explicit Parser(std::string_view input) : s_(input) {}

    NodePtr parse() {
        NodePtr node = expression();
        space();
        if (pos_ != s_.size()) fail("unexpected trailing input");
        return node;
    }

   private:
    std::string_view s_;
    std::size_t pos_ = 0;

    [[noreturn]] void fail(const char* message) const {
        throw std::runtime_error(std::string(message) + " at offset " + std::to_string(pos_) + " in '" +
                                 std::string(s_) + "'");
    }

    void space() {
        while (pos_ < s_.size() && (s_[pos_] == ' ' || s_[pos_] == '\t')) ++pos_;
    }

    bool take(char c) {
        space();
        if (pos_ < s_.size() && s_[pos_] == c) {
            ++pos_;
            return true;
        }
        return false;
    }

    void expect(char c) {
        if (!take(c)) fail("expected character");
    }

    NodePtr expression() { return ternary(); }

    NodePtr ternary() {
        NodePtr lhs = additive();
        space();
        if (pos_ < s_.size() && s_[pos_] == '>') {
            ++pos_;
            NodePtr rhs = additive();
            expect('?');
            NodePtr yes = expression();
            expect(':');
            NodePtr no = expression();
            return std::make_unique<Select>(std::move(lhs), std::move(rhs), std::move(yes), std::move(no));
        }
        return lhs;
    }

    NodePtr additive() {
        NodePtr node = multiplicative();
        for (;;) {
            space();
            if (pos_ >= s_.size() || (s_[pos_] != '+' && s_[pos_] != '-')) return node;
            char op = s_[pos_++];
            node = std::make_unique<Binary>(op, std::move(node), multiplicative());
        }
    }

    NodePtr multiplicative() {
        NodePtr node = unary();
        for (;;) {
            space();
            if (pos_ >= s_.size() || (s_[pos_] != '*' && s_[pos_] != '/')) return node;
            char op = s_[pos_++];
            node = std::make_unique<Binary>(op, std::move(node), unary());
        }
    }

    NodePtr unary() {
        if (take('-')) return std::make_unique<Negate>(unary());
        if (take('+')) return unary();
        return primary();
    }

    NodePtr primary() {
        space();
        if (pos_ >= s_.size()) fail("expected expression");
        char c = s_[pos_];
        if (c == 'x') {
            ++pos_;
            return std::make_unique<Variable>(false);
        }
        if (c == 'y') {
            ++pos_;
            return std::make_unique<Variable>(true);
        }
        if (c == '(') {
            ++pos_;
            NodePtr node = expression();
            expect(')');
            return node;
        }
        if ((c >= '0' && c <= '9') || c == '.') return number();
        fail("expected number, variable, or '('");
    }

    NodePtr number() {
        std::size_t begin = pos_;
        bool digits = false;
        while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') {
            ++pos_;
            digits = true;
        }
        if (pos_ < s_.size() && s_[pos_] == '.') {
            ++pos_;
            while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') {
                ++pos_;
                digits = true;
            }
        }
        if (!digits) fail("invalid number");
        std::string token(s_.substr(begin, pos_ - begin));
        char* end = nullptr;
        double value = std::strtod(token.c_str(), &end);
        if (!end || *end != '\0') fail("invalid number");
        return std::make_unique<Number>(value);
    }
};

struct JitFunction {
    void* mapping = nullptr;
    std::size_t length = 0;
    double (*call)(double, double) = nullptr;

    JitFunction() = default;
    JitFunction(const JitFunction&) = delete;
    JitFunction& operator=(const JitFunction&) = delete;
    JitFunction(JitFunction&& other) noexcept
        : mapping(std::exchange(other.mapping, nullptr)), length(std::exchange(other.length, 0)),
          call(std::exchange(other.call, nullptr)) {}
    JitFunction& operator=(JitFunction&& other) noexcept {
        if (this != &other) {
            release();
            mapping = std::exchange(other.mapping, nullptr);
            length = std::exchange(other.length, 0);
            call = std::exchange(other.call, nullptr);
        }
        return *this;
    }
    ~JitFunction() { release(); }

    void release() {
        if (mapping) munmap(mapping, length);
        mapping = nullptr;
        length = 0;
        call = nullptr;
    }
};

JitFunction compile_function(const std::string& formula, NodePtr ast, std::string& source) {
    source = "double evaluate(double x, double y) { return ";
    ast->emit(source);
    source += "; }\n";

    lzcc::CompileRequest request;
    request.set_source_text(source, "generated_formula.c").set_emit_function("evaluate");
    request.optimization = "-O2";
    request.capture_output = true;

    lzcc::CompileResult result = lzcc::compile(request);
    if (!result.ok()) {
        std::fprintf(stderr, "JIT compile failed for '%s':\n%s\n", formula.c_str(), result.diagnostics.c_str());
        throw std::runtime_error("liblzcc failed to compile generated formula");
    }
    if (result.artifact.empty()) throw std::runtime_error("liblzcc returned empty machine code");

    long page = sysconf(_SC_PAGESIZE);
    if (page <= 0) throw std::runtime_error("sysconf(_SC_PAGESIZE) failed");
    std::size_t len = (result.artifact.size() + std::size_t(page) - 1) / std::size_t(page) * std::size_t(page);
    void* memory = mmap(nullptr, len, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (memory == MAP_FAILED) throw std::runtime_error("mmap failed");
    std::memcpy(memory, result.artifact.data(), result.artifact.size());

    JitFunction fn;
    fn.mapping = memory;
    fn.length = len;
    fn.call = reinterpret_cast<double (*)(double, double)>(memory);
    return fn;
}

}  // namespace

int main() {
    if (lzcc_compile_abi_version() != LZCC_COMPILE_ABI_VERSION) {
        std::fprintf(stderr, "unexpected liblzcc ABI version %u (header %u)\n", lzcc_compile_abi_version(),
                     LZCC_COMPILE_ABI_VERSION);
        return 1;
    }

    const char* formulas[] = {
        "x * x + 3.0 * y - 1.0",
        "(x + y) * 0.5 - x / 3.0",
        "-x * 0.25 + (y + 1.5) * 2.0",
        "x > y ? x * x - y : y * y - x",
        "1.0 / (2.0 + x * x) + 0.125 * y",
    };
    const double samples[] = {-2.0, -1.5, -1.0, -0.5, 0.0, 0.5, 1.0, 1.5, 2.0};

    unsigned compiles = 0, evaluations = 0;
    for (const char* formula : formulas) {
        Parser parser(formula);
        NodePtr ast = parser.parse();
        std::string source;
        JitFunction fn = compile_function(formula, std::move(ast), source);
        ++compiles;

        Parser check_parser(formula);
        NodePtr interpreted = check_parser.parse();
        for (double x : samples) {
            for (double y : samples) {
                double expected = interpreted->eval(x, y);
                double actual = fn.call(x, y);
                ++evaluations;
                if (!std::isfinite(actual) || std::fabs(actual - expected) > 1e-9 * (1.0 + std::fabs(expected))) {
                    std::fprintf(stderr, "JIT mismatch for '%s' at x=%g y=%g: got %.17g expected %.17g\n", formula, x,
                                 y, actual, expected);
                    return 1;
                }
            }
        }
    }

    {
        const char* formula = formulas[0];
        Parser parser(formula);
        NodePtr ast = parser.parse();
        std::string source;
        JitFunction fn = compile_function(formula, std::move(ast), source);
        ++compiles;
        if (std::fabs(fn.call(3.0, 4.0) - 20.0) > 1e-12) {
            std::fprintf(stderr, "JIT repeat compile returned a wrong result\n");
            return 1;
        }
        ++evaluations;
    }

    std::printf("jit app: %u compiles, %u evaluations\n", compiles, evaluations);
    return 0;
}
