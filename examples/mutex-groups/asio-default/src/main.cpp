#include <cassert>
import std;
import mcpplibs.mwrap.boost.asio;

int main() {
    namespace asio = boost::asio;
    assert(std::string_view(mcpplibs::mwrap::boost_asio_ssl::backend_name()) == "none");
    assert(std::string_view(mcpplibs::mwrap::boost_asio_ssl::runtime_version()) == "none");

    asio::io_context io;
    bool ran = false;
    asio::post(io, [&] { ran = true; });
    io.run();
    assert(ran);

    std::println("asio-default OK: backend={}",
                 mcpplibs::mwrap::boost_asio_ssl::backend_name());
    return 0;
}
