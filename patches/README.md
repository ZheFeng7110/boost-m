# patches

Adaptations of the vendored Boost tree. `tools/apply_patches.py` applies every
`*.patch` here to `upstream/boost/` after `tools/import_boost.py` restored the
pinned release, and is idempotent in both directions (an applied patch is
skipped by the reverse check; `patch -p1` is the fallback without Git).

The patches are minimal upstream adaptations: TU-local objects promoted to
`inline constexpr` so a CMI and a consumer GMF cannot emit the same mangled
symbol twice; internal-linkage/static helpers given external linkage for the
export surface; platform guards for the vendored 1.93.0 tree; the `system`
split that moves function-local statics out of headers.

Only the vendored tree is patched. The module layer is not: the export lists
under `generated/exports/` are written by `tools/gen_exports.py` alone — every
guard, drop or verbatim line it needs is a rule with a written reason in
`tools/export_policy.toml` — and `src/*.cppm` are hand-maintained facades that
`gen_exports.py --check` verifies against the generated data. Nothing is
replayed over generator output.

`container.patch`, `move.patch`, `numeric.patch`, and `openmethod.patch`
were removed in Boost 1.93.0 because upstream fixed the underlying issues
(`pmr/devector.hpp` include guard, `AdaptiveSortInsertionSortThreshold` removal,
ublas tensor refactoring removing `strides.hpp` and `BOOST_UBLAS_INLINE` before
`template<...>`, and `std::decay_t<decltype(Fn)>` in `override_aux`).
`decimal.patch` now delegates `boost/decimal/detail/int128.hpp` and
`boost/decimal/detail/fenv_rounding.hpp` to the standalone `<boost/int128/...>`
headers added in Boost 1.93.0 so both libraries share a single `boost::int128`
definition without ODR collisions. `int128.patch` promotes
`BOOST_INT128_INLINE_CONSTEXPR` to `inline constexpr` under C++17+.
`serialization.patch` dropped `codecvt_null.{hpp,cpp}` (upstream switched to
`BOOST_WARCHIVE_DECL`), and `math.patch` dropped `constants.hpp` and
`lambert_w_lookup_table.ipp` (upstream switched to `BOOST_MATH_INLINE_CONSTEXPR`).
`safe_numerics.patch` also names the formerly anonymous namespace around
`legal_overload_impl` in `safe_base_operations.hpp` as `legal_overload_detail`
(with `using legal_overload_detail::legal_overload;`) so GCC 16 does not reject
exported operators for exposing a TU-local entity.

`algorithm.patch` fixes an upstream bug rather than adapting to modules:
`boost/algorithm/cxx17/transform_inclusive_scan.hpp` reuses the include guard
of `transform_reduce.hpp`, so a translation unit that includes both loses the
second one. The algorithm module's GMF includes them in that order, and
`boost::algorithm::transform_reduce` was missing from its export list; plain
`#include` consumers hit the same bug. The patch gives the header its own guard.

`convert.patch` is the TU-local-object case: `boost::throw_on_failure` was a
namespace-scope `const` object (internal linkage), which a module cannot
export; it becomes `inline constexpr`.

`bimap.patch` is the same case: the `_key` / `_data` lambda placeholders
of `boost/bimap/support/lambda.hpp` were references in an anonymous
namespace; they become `inline constexpr`, as `boost::lambda::_1` did.

`cobalt.patch` is the same case: the completion tokens `use_op` and
`use_task` and the awaitable tags `this_coro::allocator`, `cancelled` and
`initial`, and the protocol constants of `cobalt::io` (`tcp_v4`, `udp`,
`local_stream`, ...) are namespace-scope `constexpr` objects; they become
`inline constexpr`.

`interprocess.patch` is the same case: the creation tags (`create_only`,
`open_or_create`, ...), the lock options (`defer_lock`, `try_to_lock`,
`accept_ownership`) and `offset_type_alignment` were namespace-scope
`static const` objects, and `ec_table`, which an inline function reads, was a
`static` array (a consumer would read a module-internal copy, as with regex's
message tables); they become `BOOST_INLINE_CONSTEXPR`.

`json.patch` is the same case: `BOOST_JSON_INLINE_VARIABLE` declared
`object_kind`, `array_kind` and `string_kind` as references in an anonymous
namespace; the macro now declares them `inline constexpr`.

`url.patch` is the TU-local-object case at scale: Boost.URL's character sets
and grammar rules (`grammar::alnum_chars`, `unreserved_chars`, `uri_rule`,
`authority_rule`, ...) are namespace-scope `constexpr` objects, which have
internal linkage and cannot be exported, so the url module lacked them. The
patch spells them `BOOST_INLINE_CONSTEXPR`, as upstream already does for
`absolute_uri_rule` and `origin_form_rule`.

`math.patch`: the `float_constants` / `double_constants` /
`long_double_constants` objects of `BOOST_DEFINE_MATH_CONSTANT` and the
nonfinite facet flags (`legacy`, `signed_zero`, `trap_infinity`, `trap_nan`) had
internal linkage (`static constexpr`, `const int`) and were not exported; they
become `inline constexpr` (the facet header spells it `BOOST_INLINE_CONSTEXPR`
and now includes `boost/config.hpp`, which Boost.Math leaves out under
`BOOST_MATH_STANDALONE`). `tools/cubic_roots.hpp` called `sin` and the
optimizers' line search `fabs` unqualified with no `using std::...`, so they
found `::sin` / `::fabs` of the C library header, which a module's importers do
not see; the using-declarations are added. The third change is an upstream bug:
`ooura_fourier_cos<double>` computes its nodes in `long double`, and where
that type's `exp` has a narrower range than the type (musl's 113-bit
`expl` is the `double` one, the linux-gcc-arm64 leg) `exp(-eta)` overflows on
the last little node; its weight becomes NaN at a node of 0, which the cosine
loop (unlike the sine one) accepts, so every estimate is NaN. The loop now
stops at a non-finite weight; the true weight there has already underflowed.

`variant.patch` works around a gcc 16.1 internal compiler error:
`boost/variant/detail/has_result_type.hpp` declares its `no` type as a
typedef of an unnamed struct inside a class template, and gcc segfaults when
a module importer instantiates it (every `boost::geometry::index::rtree`
use, through the variant of its nodes). The struct is named.

`thread.patch` and the export part of `serialization.patch` keep the package
from declaring exports on Windows. On the MSVC ABI, mcpp writes a `.def` for
a shared library only when none of its objects declares an export (a declared
one decides the whole surface; GNU ld's auto-export follows the same rule), so
a single `dllexport` left the shared package DLL publishing nothing but itself
and `tests/dll` failed to link. There were three of them, none tied to a DLL
build of Boost: the LNK4221 placeholder `foo` in thread's `win32/tss_dll.cpp`,
now a plain extern function; `codecvt_null<wchar_t>`, `BOOST_SYMBOL_EXPORT`
in every build, now only under `BOOST_SERIALIZATION_DYN_LINK` /
`BOOST_ALL_DYN_LINK`; and `BOOST_DLLEXPORT` in
`boost/serialization/force_include.hpp`, which keeps registration code from
being dropped. On clang for Windows it is now empty and `BOOST_USED` is
`__attribute__((used))`, which is what ELF builds already use; cl also leaves
it empty unless `BOOST_SERIALIZATION_DYN_LINK` / `BOOST_ALL_DYN_LINK` is
defined.

Every patch is reviewed against the 1.93.0 tag it was written for;
`upstream/boost/SOURCE.md` records the archive and checksum the tree comes
from. A patch that neither applies nor is already applied fails the replay.

`config_cstdlib.patch` gives `boost/cstdlib.hpp`'s exit codes (`exit_success`,
`exit_failure`, `exit_exception_failure`, `exit_test_failure`) the
`BOOST_INLINE_CONSTEXPR` spelling (and the `boost/config.hpp` include that
defines it): namespace-scope `const int` objects are TU-local, so the config
module could not export them, and the Boost.Math examples return them from
`main`.

`type_erasure.patch` disables `BOOST_TYPE_ERASURE_SFINAE_FRIENDLY_CONSTRUCTORS`
under `BOOST_MSVC` in `boost/type_erasure/detail/access.hpp`. When enabled,
`boost::type_erasure::any<Concept, T>` inherits from
`any_constructor_control<any_constructor_impl<Concept, T>>`, whose base
`compute_bases<any<Concept, T>, Concept, T>::type` forms a mutual CRTP cycle
that triggers a native MSVC C++20 modules IFC serializer ICE (`fatal error
C1001`, `msc1.cpp:1678`). Disabling the macro on `BOOST_MSVC` selects
upstream's direct-CRTP fallback without affecting GCC or Clang (`clang-cl`
does not define `BOOST_MSVC`); the 13 helper symbols declared only under that
macro are guarded in `tools/export_policy.toml`.

`bloom.patch`, `charconv.patch`, `decimal.patch`, `histogram.patch`,
`move.patch`, `sort.patch`, `unordered.patch`, `winapi.patch`, and the
MSVC-module additions to `accumulators.patch`, `interprocess.patch`,
`json.patch`, `math.patch`, `mqtt5.patch`, `serialization.patch`,
`system.patch`, and `url.patch` promote internal-linkage `static inline`
functions (`mm_testc_si128`, `nbits32`, `nbits64`, `get_singleton_module`),
internal-linkage namespace-scope `constexpr`/`static const` tables and tags
(`default_bucket_count`, `default_map_options`, `default_location`,
`INVALID_HANDLE_VALUE_`, `invalid_handle_value`, `hkey_local_machine`,
`key_query_value`, `AdaptiveSortInsertionSortThreshold`, `tmsb`,
`literal_strings`/`literal_sizes`, `lambert_w_lookup::*`, `charconv` /
`decimal` / `int128` lookup tables, `histogram::axis::option::*`, `mqtt5`
reason codes / encoder defs, and `url` detail charsets / rules), and
`BOOST_MSVC`-guarded anonymous-namespace references in
`boost/accumulators/numeric/functional*.hpp` to `inline` /
`BOOST_INLINE_CONSTEXPR` so native MSVC C++20 modules can emit, initialize, and
link them from imported templates (`C2129` / `C7631` / `C2039` / `C2065` /
`LNK2001`).

`openmethod.patch` passes `std::decay_t<decltype(Fn)>` to `override_aux` in
`boost/openmethod/core.hpp` so MSVC 14.52 matches the function-pointer partial
specialization.

`asio.patch` also selects `<wolfssl/openssl/...>` directly when
`BOOST_ASIO_USE_WOLFSSL` is defined. The native wolfSSL include root is already
public; the additional OpenSSL compatibility include root needs to be exposed
only by `compat.wolfssl[asio]`. Remove the SSL-header hunk once
[mcpp#1106](https://github.com/mcpp-community/mcpp/issues/1106) is implemented
and the index descriptor uses feature-gated `include_dirs`.
The SSL verification-mode constants use Asio's inline-variable macro so
the module can export them on C++23.

`asio.patch` and `url.patch` also work around native MSVC 14.52 C++20 module
IFC bugs: `friend` declarations on GMF classes are not preserved across IFC
import (breaking `private:` `query`/`require` on Asio executors and `private:`
constructors/destructors on `url_view_base`/`url_base`/`static_url_base`, so
the former stay `public:` under `BOOST_ASIO_MSVC` and the latter become
`protected:`), Asio's `proxy`/`static_proxy` SFINAE wrappers in `require.hpp`,
`query.hpp`, `prefer.hpp`, `require_concept.hpp`, and `execution/*.hpp` fail
expression SFINAE after IFC import (so `BOOST_ASIO_MSVC` takes upstream's
`typedef T type;` fallback), `url_view_base::shared_impl` inheriting from
`url_view` causes a circular IFC deserialization (`C2504`, resolved by moving
it to `detail::url_view_shared_impl`), and MSVC's IFC serializer drops `const`
from `char const*&` in `boost::urls::grammar::Rule` and `RangeRule` `requires`
parameter lists (delegated to `is_rule<T>::value` / `is_range_rule<T>::value`
under `BOOST_MSVC`).
