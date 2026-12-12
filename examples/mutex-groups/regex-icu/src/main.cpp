#include <cassert>
import std;
import mcpplibs.mwrap.boost.regex;

int main() {
    static_assert(mcpplibs::mwrap::boost_regex_icu::enabled);

    // Match Unicode "Other Letter" characters (\p{Lo} — e.g. CJK ideographs)
    // using Boost.Regex + ICU (u32regex).
    boost::u32regex re = boost::make_u32regex("\\p{Lo}+");
    std::string utf8 = "Hello 世界 2026";
    boost::smatch m;
    assert(boost::u32regex_search(utf8, m, re));
    assert(m[0].str() == "世界");

    std::string replaced = boost::u32regex_replace(utf8, re, std::string("ICU"));
    assert(replaced == "Hello ICU 2026");

    std::println("regex-icu OK: icu={} matched='{}' replaced='{}'",
                 mcpplibs::mwrap::boost_regex_icu::enabled, m[0].str(), replaced);
    return 0;
}
