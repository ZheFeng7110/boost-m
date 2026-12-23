// mcpplibs.mwrap.boost.functional smoke — old-style binders / negators / mem_fun / factory.
// C4 (2026-09-07): boost::mem_fn moved to mcpplibs.mwrap.boost.bind (first-wins — bind's
// own mem_fn.hpp; bind now precedes functional in the claim order), so the
// mem_fn assertion imports mcpplibs.mwrap.boost.bind as well.
#include "test_assert.hpp"
import std;
import mcpplibs.mwrap.boost.functional;
import mcpplibs.mwrap.boost.bind;

int main() {
    struct less_t {
        typedef int first_argument_type;
        typedef int second_argument_type;
        typedef bool result_type;
        bool operator()(int a, int b) const { return a < b; }
    };
    struct minus_t {
        typedef int first_argument_type;
        typedef int second_argument_type;
        typedef int result_type;
        int operator()(int a, int b) const { return a - b; }
    };
    less_t less_;
    minus_t minus_;
    assert(boost::bind1st(less_, 5)(6));
    assert(!boost::bind2nd(less_, 5)(6));
    assert(boost::not1(boost::bind2nd(less_, 5))(6));
    assert(boost::bind1st(minus_, 10)(4) == 6);
    struct Foo {
        int get() const { return 42; }
    };
    Foo f;
    assert(boost::mem_fn(&Foo::get)(f) == 42);
    assert(boost::mem_fun(&Foo::get)(&f) == 42);
    auto p = boost::factory<std::vector<int>*>()();
    assert(p->empty());
    delete p;
    auto sp = boost::factory<std::shared_ptr<int>>()(7);
    assert(*sp == 7);
    // overloaded_function takes its targets as boost::function, so the module
    // brings that name too.
    boost::function<int(int)> inc = [](int i) { return i + 1; };
    boost::function<int(char const*, int)> first = [](char const* s, int i) { return s[0] + i; };
    boost::overloaded_function<int(int), int(char const*, int)> both(inc, first);
    assert(both(41) == 42);
    assert(both("A", 1) == 'B');
    return 0;
}
