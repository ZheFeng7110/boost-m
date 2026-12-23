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

    const char16_t* u16 = u"Hello 世界 2026";
    const auto u16_len = std::char_traits<char16_t>::length(u16);
    boost::u16match m16;
    assert(boost::u32regex_search(u16, m16, re));
    assert(m16[0].matched);

    boost::u32match m32;
    using u32char = std::remove_cvref_t<decltype(*m32[0].first)>;
    const std::array<u32char, 2> u32 = {0x4E16, 0x754C};
    assert(boost::u32regex_search(u32.data(), u32.data() + u32.size(), m32, re));
    assert(m32[0].matched);

    boost::utf8regex_iterator it8(utf8.c_str(), utf8.c_str() + utf8.size(), re), end8;
    assert(it8 != end8 && (*it8)[0].str() == "世界");

    boost::utf16regex_iterator it16(u16, u16 + u16_len, re), end16;
    assert(it16 != end16);

    boost::utf32regex_iterator it32(u32.data(), u32.data() + u32.size(), re), end32;
    assert(it32 != end32);

    boost::utf8regex_token_iterator tok8(utf8.c_str(), utf8.c_str() + utf8.size(), re), tok8_end;
    assert(tok8 != tok8_end && tok8->str() == "世界");

    boost::utf16regex_token_iterator tok16(u16, u16 + u16_len, re), tok16_end;
    assert(tok16 != tok16_end);

    boost::utf32regex_token_iterator tok32(u32.data(), u32.data() + u32.size(), re), tok32_end;
    assert(tok32 != tok32_end);

    std::println("regex-icu OK: icu={} matched='{}' replaced='{}'",
                 mcpplibs::mwrap::boost_regex_icu::enabled, m[0].str(), replaced);
    return 0;
}
