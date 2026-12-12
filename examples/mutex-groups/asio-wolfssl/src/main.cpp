#include <cassert>
#include <cstring>
import std;
import mcpplibs.mwrap.boost.asio;

int main() {
    namespace asio = boost::asio;
    assert(std::string_view(mcpplibs::mwrap::boost_asio_ssl::backend_name()) == "wolfssl");
    const char* ver = mcpplibs::mwrap::boost_asio_ssl::runtime_version();
    assert(ver != nullptr && std::strstr(ver, "5.9.") != nullptr);

    asio::io_context io;
    bool ran = false;
    asio::post(io, [&] { ran = true; });
    io.run();
    assert(ran);

    std::println("asio-wolfssl OK: backend={} version={}",
                 mcpplibs::mwrap::boost_asio_ssl::backend_name(), ver);
    return 0;
}
