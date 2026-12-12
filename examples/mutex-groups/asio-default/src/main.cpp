#include <cassert>
#include <cstring>
import std;
import mcpplibs.mwrap.boost.asio;

int main() {
    namespace asio = boost::asio;
    assert(std::string_view(mcpplibs::mwrap::boost_asio_ssl::backend_name()) == "openssl");
    const char* ver = mcpplibs::mwrap::boost_asio_ssl::runtime_version();
    assert(ver != nullptr && std::strstr(ver, "OpenSSL") != nullptr);

    asio::ssl::context ctx(asio::ssl::context::tls_client);
    ctx.set_default_verify_paths();

    asio::io_context io;
    bool ran = false;
    asio::post(io, [&] { ran = true; });
    io.run();
    assert(ran);

    std::println("asio-default OK: backend={} version={}",
                 mcpplibs::mwrap::boost_asio_ssl::backend_name(), ver);
    return 0;
}
