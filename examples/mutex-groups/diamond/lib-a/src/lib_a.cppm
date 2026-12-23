export module diamond.lib_a;
import mcpplibs.mwrap.boost.asio;
import mcpplibs.mwrap.boost.regex;

export namespace diamond::lib_a {
const char* ssl_backend() noexcept {
    return mcpplibs::mwrap::boost_asio_ssl::backend_name();
}
bool icu_enabled() noexcept {
    return mcpplibs::mwrap::boost_regex_icu::enabled;
}
}
