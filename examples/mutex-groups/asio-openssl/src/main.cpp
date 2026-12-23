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
    ctx.set_verify_mode(asio::ssl::verify_peer);
    ctx.set_verify_callback(asio::ssl::host_name_verification("localhost"));
    assert(&asio::error::ssl_category == &asio::error::get_ssl_category());
    assert(&asio::ssl::error::stream_category == &asio::ssl::error::get_stream_category());

    asio::io_context io;
    bool ran = false;
    asio::post(io, [&] { ran = true; });
    io.run();
    assert(ran);

    std::println("asio-openssl OK: backend={} version={}",
                 mcpplibs::mwrap::boost_asio_ssl::backend_name(), ver);
    return 0;
}
