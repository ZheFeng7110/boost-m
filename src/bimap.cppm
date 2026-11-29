// mcpplibs.mwrap.boost.bimap — module facade over generated/exports/bimap.inc
// (hand-maintained; tools/gen_exports.py --check verifies its GMF include set)
module;
#include <boost/bimap.hpp>
#include <boost/bimap/container_adaptor/support/iterator_facade_converters.hpp>
#include <boost/bimap/list_of.hpp>
#include <boost/bimap/multiset_of.hpp>
#include <boost/bimap/property_map/set_support.hpp>
#include <boost/bimap/property_map/unordered_set_support.hpp>
#include <boost/bimap/relation/mutant_relation.hpp>
#include <boost/bimap/relation/support/get_pair_functor.hpp>
#include <boost/bimap/relation/support/is_tag_of_member_at.hpp>
#include <boost/bimap/relation/support/opposite_tag.hpp>
#include <boost/bimap/support/lambda.hpp>
#include <boost/bimap/support/value_type_by.hpp>
#include <boost/bimap/tags/support/apply_to_value_type.hpp>
#include <boost/bimap/tags/support/is_tagged.hpp>
#include <boost/bimap/tags/support/overwrite_tagged.hpp>
#include <boost/bimap/unconstrained_set_of.hpp>
#include <boost/bimap/unordered_multiset_of.hpp>
#include <boost/bimap/vector_of.hpp>

export module mcpplibs.mwrap.boost.bimap;

export import mcpplibs.mwrap.boost.assert;
export import mcpplibs.mwrap.boost.concept_check;
export import mcpplibs.mwrap.boost.config;
export import mcpplibs.mwrap.boost.core;
export import mcpplibs.mwrap.boost.functional;
export import mcpplibs.mwrap.boost.iterator;
export import mcpplibs.mwrap.boost.lambda;
export import mcpplibs.mwrap.boost.multi_index;
export import mcpplibs.mwrap.boost.type_traits;
export import mcpplibs.mwrap.boost.utility;

#include "../generated/exports/bimap.inc"

