// mcpplibs.mwrap.boost.int128 — module facade
module;
#include <boost/int128.hpp>
#include <boost/int128/charconv.hpp>
#include <boost/int128/fmt_format.hpp>
#include <boost/int128/random.hpp>

export module mcpplibs.mwrap.boost.int128;

export import mcpplibs.mwrap.boost.assert;
export import mcpplibs.mwrap.boost.charconv;
export import mcpplibs.mwrap.boost.core;

#include "../generated/exports/int128.inc"
