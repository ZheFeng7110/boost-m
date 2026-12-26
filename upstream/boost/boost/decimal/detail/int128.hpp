// Copyright 2025 Matt Borland
// Distributed under the Boost Software License, Version 1.0.
// https://www.boost.org/LICENSE_1_0.txt

#ifndef BOOST_DECIMAL_DETAIL_INT128_HPP
#define BOOST_DECIMAL_DETAIL_INT128_HPP

// boost-m vendored edit: delegate to standalone <boost/int128/...> so
// Boost.Decimal and Boost.Int128 share a single definition of boost::int128
// instead of colliding on ODR when both headers or modules are used together.
#include <boost/decimal/detail/config.hpp>

#ifdef BOOST_DECIMAL_DETAIL_INT128_ENABLE_CUDA
#  ifndef BOOST_INT128_ENABLE_CUDA
#    define BOOST_INT128_ENABLE_CUDA
#  endif
#endif

#include <boost/int128/int128.hpp>
#include <boost/int128/bit.hpp>
#include <boost/int128/iostream.hpp>
#include <boost/int128/literals.hpp>
#include <boost/int128/numeric.hpp>

// Decimal-local: Boost.Decimal refers to the types by their pre-rename names
namespace boost {
namespace int128 {
using uint128_t = uint128;
using int128_t = int128;
} // namespace int128
} // namespace boost

#ifdef BOOST_INT128_HAS_INT128
#  define BOOST_DECIMAL_DETAIL_INT128_HAS_INT128
#endif
#ifdef BOOST_INT128_HAS_X86_64_DIVQ
#  define BOOST_DECIMAL_DETAIL_INT128_HAS_X86_64_DIVQ
#endif
#ifdef BOOST_INT128_IS_CONSTANT_EVALUATED
#  define BOOST_DECIMAL_DETAIL_INT128_IS_CONSTANT_EVALUATED(x) BOOST_INT128_IS_CONSTANT_EVALUATED(x)
#endif
#ifdef BOOST_INT128_ASSERT_MSG
#  define BOOST_DECIMAL_DETAIL_INT128_ASSERT_MSG(expr, msg) BOOST_INT128_ASSERT_MSG(expr, msg)
#endif
#ifdef BOOST_INT128_NO_CONSTEVAL_DETECTION
#  define BOOST_DECIMAL_DETAIL_INT128_NO_CONSTEVAL_DETECTION
#endif
#ifdef BOOST_INT128_UINT128_C
#  define BOOST_DECIMAL_DETAIL_INT128_UINT128_C(x) BOOST_INT128_UINT128_C(x)
#endif

#endif // BOOST_DECIMAL_DETAIL_INT128_HPP
