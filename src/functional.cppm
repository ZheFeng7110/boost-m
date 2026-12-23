// mcpplibs.mwrap.boost.functional — module facade over generated/exports/functional.inc
// (hand-maintained; tools/gen_exports.py --check verifies its GMF include set)
module;
#include <boost/functional.hpp>
#include <boost/functional/factory.hpp>
#include <boost/functional/forward_adapter.hpp>
#include <boost/functional/hash.hpp>
#include <boost/functional/hash/extensions.hpp>
#include <boost/functional/hash/hash.hpp>
#include <boost/functional/hash/hash_fwd.hpp>
#include <boost/functional/hash_fwd.hpp>
#include <boost/functional/identity.hpp>
#include <boost/functional/lightweight_forward_adapter.hpp>
#include <boost/functional/overloaded_function.hpp>
#include <boost/functional/value_factory.hpp>

export module mcpplibs.mwrap.boost.functional;

export import mcpplibs.mwrap.boost.assert;
export import mcpplibs.mwrap.boost.config;
export import mcpplibs.mwrap.boost.container_hash;
export import mcpplibs.mwrap.boost.core;
export import mcpplibs.mwrap.boost.function;
export import mcpplibs.mwrap.boost.type_traits;
export import mcpplibs.mwrap.boost.utility;

#include "../generated/exports/functional.inc"

