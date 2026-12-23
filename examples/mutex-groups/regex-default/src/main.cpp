#include <cassert>
import std;
import mcpplibs.mwrap.boost.regex;

int main() {
    static_assert(!mcpplibs::mwrap::boost_regex_icu::enabled);
    boost::regex re("([a-z]+)-([0-9]+)");
    boost::smatch m;
    std::string input = "boost-192";
    assert(boost::regex_match(input, m, re));
    assert(m[1] == "boost" && m[2] == "192");
    std::println("regex-default OK: icu={} match={}/{}",
                 mcpplibs::mwrap::boost_regex_icu::enabled, m[1].str(), m[2].str());
    return 0;
}
