//
// Copyright (c) 2022 alandefreitas (alandefreitas@gmail.com)
//
// Distributed under the Boost Software License, Version 1.0. (See accompanying
// file LICENSE_1_0.txt or copy at http://www.boost.org/LICENSE_1_0.txt)
//
// Official repository: https://github.com/boostorg/url
//

#ifndef BOOST_URL_RFC_DETAIL_CHARSETS_HPP
#define BOOST_URL_RFC_DETAIL_CHARSETS_HPP

#include <boost/url/rfc/pchars.hpp>
#include <boost/url/rfc/sub_delim_chars.hpp>
#include <boost/url/rfc/unreserved_chars.hpp>

namespace boost {
namespace urls {
namespace detail {

struct empty_chars_t
{
    constexpr
    bool
    operator()(char) const noexcept
    {
        return false;
    }
};

BOOST_INLINE_CONSTEXPR
empty_chars_t
empty_chars{};

BOOST_INLINE_CONSTEXPR
auto
user_chars =
    unreserved_chars + sub_delim_chars;

BOOST_INLINE_CONSTEXPR
auto
password_chars =
    unreserved_chars + sub_delim_chars + ':';

BOOST_INLINE_CONSTEXPR
auto
userinfo_chars =
    password_chars;

BOOST_INLINE_CONSTEXPR
auto
host_chars =
    unreserved_chars + sub_delim_chars;

BOOST_INLINE_CONSTEXPR
auto
reg_name_chars =
    unreserved_chars + '-' + '.';

BOOST_INLINE_CONSTEXPR
auto
segment_chars =
    pchars;

BOOST_INLINE_CONSTEXPR
auto
path_chars =
    segment_chars + '/';

BOOST_INLINE_CONSTEXPR
auto
query_chars =
    pchars + '/' + '?' + '[' + ']';

BOOST_INLINE_CONSTEXPR
grammar::lut_chars
query_ignore_chars =
    "&=+";

BOOST_INLINE_CONSTEXPR
auto
param_key_chars = pchars
    + '/' + '?' + '[' + ']'
    - '&' - '=';

BOOST_INLINE_CONSTEXPR
auto
param_value_chars = pchars
    + '/' + '?'
    - '&';

BOOST_INLINE_CONSTEXPR
auto
fragment_chars =
    pchars + '/' + '?' + '#';

BOOST_INLINE_CONSTEXPR
auto
nocolon_pchars =
    pchars - ':';

} // detail
} // urls
} // boost

#endif
