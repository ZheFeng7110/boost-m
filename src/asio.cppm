// mcpplibs.mwrap.boost.asio — module facade over generated/exports/asio.inc
// (hand-maintained; tools/gen_exports.py --check verifies its GMF include set)
module;
#include <boost/asio.hpp>
#include <boost/asio/deadline_timer.hpp>
#include <boost/asio/experimental/as_single.hpp>
#include <boost/asio/experimental/awaitable_operators.hpp>
#include <boost/asio/experimental/channel.hpp>
#include <boost/asio/experimental/co_composed.hpp>
#include <boost/asio/experimental/co_spawn.hpp>
#include <boost/asio/experimental/concurrent_channel.hpp>
#include <boost/asio/experimental/promise.hpp>
#include <boost/asio/experimental/use_coro.hpp>
#include <boost/asio/experimental/use_promise.hpp>
#include <boost/asio/fwd.hpp>
#include <boost/asio/spawn.hpp>
#include <boost/asio/ssl/stream_base.hpp>
#if defined(MCPP_FEATURE_BACKEND_ASIO_OPENSSL)
#include <boost/asio/ssl.hpp>
#include <openssl/crypto.h>
#elif defined(MCPP_FEATURE_BACKEND_ASIO_WOLFSSL)
#include <wolfssl/ssl.h>
#endif
#include <boost/asio/ts/net.hpp>
#include <boost/asio/unyield.hpp>
#include <boost/asio/yield.hpp>

export module mcpplibs.mwrap.boost.asio;

export import mcpplibs.mwrap.boost.align;
export import mcpplibs.mwrap.boost.assert;
export import mcpplibs.mwrap.boost.date_time;
export import mcpplibs.mwrap.boost.smart_ptr;
export import mcpplibs.mwrap.boost.system;
export import mcpplibs.mwrap.boost.type_traits;

#include "../generated/exports/asio.inc"

#if defined(MCPP_FEATURE_BACKEND_ASIO_OPENSSL)
export namespace boost { namespace asio { namespace ssl {
  using boost::asio::ssl::context_base;
  using boost::asio::ssl::host_name_verification;
  using boost::asio::ssl::verify_context;
  using boost::asio::ssl::verify_mode;
}}}

export namespace boost { namespace asio { namespace ssl { namespace error {
  using boost::asio::ssl::error::stream_errors;
  using boost::asio::ssl::error::make_error_code;
  using boost::asio::ssl::error::get_stream_category;
}}}}

export namespace mcpplibs::mwrap::boost_asio_ssl {
  inline constexpr const char* backend_name() noexcept { return "openssl"; }
  inline const char* runtime_version() noexcept { return ::OpenSSL_version(OPENSSL_VERSION); }
}
#elif defined(MCPP_FEATURE_BACKEND_ASIO_WOLFSSL)
export namespace mcpplibs::mwrap::boost_asio_ssl {
  inline constexpr const char* backend_name() noexcept { return "wolfssl"; }
  inline const char* runtime_version() noexcept { return ::wolfSSL_lib_version(); }
}
#else
export namespace mcpplibs::mwrap::boost_asio_ssl {
  inline constexpr const char* backend_name() noexcept { return "none"; }
  inline const char* runtime_version() noexcept { return "none"; }
}
#endif

