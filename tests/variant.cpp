// mcpplibs.mwrap.boost.variant smoke — recursive variant, get, visitor, comparison
#include "test_assert.hpp"
import std;
import mcpplibs.mwrap.boost.variant;

// M7: gcc 16.1.0 ICEs (Segmentation fault in has_result_type.hpp) whenever a
// consumer TU calls boost::apply_visitor — the free function instantiates
// has_result_type<Visitor> in its disable_if signature regardless of the
// visitor shape. Use the member variant::apply_visitor form instead (same
// dispatch semantics, different metaprogramming path).
struct visitor : boost::static_visitor<int> {
    int operator()(int i) const { return i + 1; }
    int operator()(std::string const& s) const { return static_cast<int>(s.size()); }
};

int main() {
    boost::variant<int, std::string> v(42);
    assert(boost::get<int>(v) == 42);
    v = std::string("ab");
    assert(boost::get<std::string>(v) == "ab");
    visitor vs;
    assert(v.apply_visitor(vs) == 2);
    boost::variant<int, std::string> w(7);
    assert(v != w && w < v);
    boost::variant<int, std::string> x = v;
    assert(v == x);
    try {
        (void)boost::get<int>(v);
        assert(false);
    } catch (boost::bad_get const&) {
    }
    boost::variant<int> only(1);
    assert(boost::get<int>(only) == 1);
    // variant's converting initializers are declared with call_traits, which
    // the module gets from mcpplibs.mwrap.boost.utility.
    static_assert(std::is_same_v<boost::call_traits<int>::param_type, int const>);
    return 0;
}
