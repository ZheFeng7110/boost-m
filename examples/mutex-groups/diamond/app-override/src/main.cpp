#include <cassert>
import std;
import diamond.lib_a;
import diamond.lib_b;
import mcpplibs.mwrap.boost.regex;

int main() {
    assert(std::string_view(diamond::lib_a::ssl_backend()) == "wolfssl");
    assert(std::string_view(diamond::lib_b::ssl_backend()) == "wolfssl");
    assert(diamond::lib_a::icu_enabled());
    assert(diamond::lib_b::icu_enabled());

    boost::u32regex re = boost::make_u32regex("\\p{Lo}+");
    std::string utf8 = "arbitrated 仲裁 OK";
    boost::smatch m;
    assert(boost::u32regex_search(utf8, m, re));
    assert(m[0].str() == "仲裁");

    std::println("diamond-app-override OK: ssl={} icu={} matched='{}'",
                 diamond::lib_a::ssl_backend(), diamond::lib_a::icu_enabled(), m[0].str());
    return 0;
}
