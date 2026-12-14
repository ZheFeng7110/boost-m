// mcpplibs.mwrap.boost.regex — module facade over generated/exports/regex.inc
// (hand-maintained; tools/gen_exports.py --check verifies its GMF include set)
module;
#include <boost/regex/concepts.hpp>
#include <boost/regex/pending/object_cache.hpp>
#include <boost/regex/pending/unicode_iterator.hpp>
#include <boost/regex/user.hpp>
#include <boost/regex/v5/cregex.hpp>
#include <boost/regex/v5/iterator_category.hpp>
#include <boost/regex/v5/iterator_traits.hpp>
#include <boost/regex/v5/perl_matcher_common.hpp>
#include <boost/regex/v5/perl_matcher_non_recursive.hpp>
#include <boost/regex/v5/regex_fwd.hpp>
#if defined(MCPP_FEATURE_BACKEND_REGEX_ICU)
#include <boost/regex/icu.hpp>
#endif

export module mcpplibs.mwrap.boost.regex;

export import mcpplibs.mwrap.boost.assert;
export import mcpplibs.mwrap.boost.concept_check;
export import mcpplibs.mwrap.boost.config;
export import mcpplibs.mwrap.boost.throw_exception;
export import mcpplibs.mwrap.boost.type_traits;

#include "../generated/exports/regex.inc"

#if defined(MCPP_FEATURE_BACKEND_REGEX_ICU)
export namespace boost {
  using boost::icu_regex_traits;
  using boost::u32regex;
  using boost::make_u32regex;
  using boost::u32regex_match;
  using boost::u32regex_search;
  using boost::u32regex_replace;
  using boost::u32regex_iterator;
  using boost::u32regex_token_iterator;
  using boost::make_u32regex_iterator;
  using boost::make_u32regex_token_iterator;
}

export namespace mcpplibs::mwrap::boost_regex_icu {
  inline constexpr bool enabled = true;
}
#else
export namespace mcpplibs::mwrap::boost_regex_icu {
  inline constexpr bool enabled = false;
}
#endif

