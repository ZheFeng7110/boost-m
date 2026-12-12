#include <cassert>
import std;
import mcpplibs.mwrap.boost.asio;

int main() {
    assert(std::string_view(mcpplibs::mwrap::boost_asio_ssl::backend_name()) == "wolfssl");
    std::println("transitive-gate OK: backend={} version={}",
                 mcpplibs::mwrap::boost_asio_ssl::backend_name(),
                 mcpplibs::mwrap::boost_asio_ssl::runtime_version());
    return 0;
}
