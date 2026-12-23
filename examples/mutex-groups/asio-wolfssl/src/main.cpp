#include <cassert>
#include <cstring>
#define USE_CERT_BUFFERS_2048
#include <wolfssl/certs_test.h>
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

    // Use the upstream wolfSSL test certificate and key for a loopback
    // handshake. The embedded certificate is only a local test fixture.
    assert(&asio::error::ssl_category == &asio::error::get_ssl_category());
    assert(&asio::ssl::error::stream_category == &asio::ssl::error::get_stream_category());
    asio::ssl::context server_ctx(asio::ssl::context::tls_server);
    server_ctx.use_certificate(asio::buffer(server_cert_der_2048), asio::ssl::context::asn1);
    server_ctx.use_private_key(asio::buffer(server_key_der_2048), asio::ssl::context::asn1);
    asio::ssl::context client_ctx(asio::ssl::context::tls_client);
    client_ctx.set_verify_mode(asio::ssl::verify_none);
    asio::ssl::stream<asio::ip::tcp::socket> client(io, client_ctx), server(io, server_ctx);
    asio::ip::tcp::acceptor listener(io, {asio::ip::address_v4::loopback(), 0});
    client.next_layer().connect(listener.local_endpoint());
    listener.accept(server.next_layer());

    io.restart();
    auto client_handshake = client.async_handshake(asio::ssl::stream_base::client, asio::use_future);
    auto server_handshake = server.async_handshake(asio::ssl::stream_base::server, asio::use_future);
    io.run_for(std::chrono::seconds(10));
    if (client_handshake.wait_for(std::chrono::seconds(0)) != std::future_status::ready ||
        server_handshake.wait_for(std::chrono::seconds(0)) != std::future_status::ready) {
        std::println("asio-wolfssl TLS handshake timed out");
        return 1;
    }
    client_handshake.get();
    server_handshake.get();

    const std::array<char, 4> message = {'p', 'i', 'n', 'g'};
    std::array<char, 4> received{};
    asio::write(client, asio::buffer(message));
    asio::read(server, asio::buffer(received));
    if (received != message) return 1;

    std::println("asio-wolfssl TLS handshake OK: backend={} version={}",
                 mcpplibs::mwrap::boost_asio_ssl::backend_name(), ver);
    return 0;
}
