// mcpplibs.mwrap.boost.int128 smoke test.
#include "test_assert.hpp"
import std;
import mcpplibs.mwrap.boost.int128;

int main() {
    using boost::int128::int128;
    using boost::int128::uint128;

    static_assert(sizeof(int128) == 16);
    static_assert(sizeof(uint128) == 16);

    constexpr int128 a = -42;
    constexpr int128 b = 100;
    static_assert(a + b == 58);
    static_assert(b - a == 142);
    static_assert(a * 2 == -84);
    static_assert(b / 10 == 10);
    static_assert(b % 30 == 10);

    constexpr uint128 u = 1;
    constexpr uint128 hi = u << 100;
    assert(hi > u);
    assert(boost::int128::popcount(hi) == 1);
    assert(boost::int128::has_single_bit(hi));
    assert(boost::int128::countr_zero(hi) == 100);
    assert(boost::int128::countl_zero(hi) == 27);

    // std::numeric_limits
    constexpr auto umax = (std::numeric_limits<uint128>::max)();
    assert(umax > hi);
    assert(boost::int128::popcount(umax) == 128);

    // Hashing
    std::hash<uint128> h;
    assert(h(hi) == h(u << 100));

    // Stream formatting
    std::ostringstream oss;
    oss << (int128(-123456789) * int128(1000000000));
    assert(oss.str() == "-123456789000000000");

    // charconv round-trip
    char buf[64]{};
    auto r = boost::charconv::to_chars(buf, buf + sizeof(buf), hi, 16);
    assert(r.ec == std::errc{});
    uint128 parsed = 0;
    auto p = boost::charconv::from_chars(buf, r.ptr, parsed, 16);
    assert(p.ec == std::errc{});
    assert(parsed == hi);

    return 0;
}
