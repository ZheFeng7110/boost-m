// mcpplibs.mwrap.boost.geometry — module facade over generated/exports/geometry.inc
// (hand-maintained; tools/gen_exports.py --check verifies its GMF include set)
module;
#include <boost/geometry.hpp>
#include <boost/geometry/algorithms/dispatch/closest_points.hpp>
#include <boost/geometry/algorithms/dispatch/distance.hpp>
#include <boost/geometry/algorithms/dispatch/expand.hpp>
#include <boost/geometry/algorithms/dispatch/is_simple.hpp>
#include <boost/geometry/algorithms/dispatch/is_valid.hpp>
#include <boost/geometry/algorithms/merge_elements.hpp>
#include <boost/geometry/core/is_areal.hpp>
#include <boost/geometry/formulas/gnomonic_intersection.hpp>
#include <boost/geometry/formulas/meridian_direct.hpp>
#include <boost/geometry/formulas/vertex_longitude.hpp>
#include <boost/geometry/geometries/adapted/boost_any.hpp>
#include <boost/geometry/geometries/adapted/boost_array.hpp>
#include <boost/geometry/geometries/adapted/boost_polygon.hpp>
#include <boost/geometry/geometries/adapted/boost_range/adjacent_filtered.hpp>
#include <boost/geometry/geometries/adapted/boost_range/filtered.hpp>
#include <boost/geometry/geometries/adapted/boost_range/reversed.hpp>
#include <boost/geometry/geometries/adapted/boost_range/sliced.hpp>
#include <boost/geometry/geometries/adapted/boost_range/strided.hpp>
#include <boost/geometry/geometries/adapted/boost_range/uniqued.hpp>
#include <boost/geometry/geometries/adapted/boost_tuple.hpp>
#include <boost/geometry/geometries/adapted/boost_variant2.hpp>
#include <boost/geometry/geometries/adapted/c_array.hpp>
#include <boost/geometry/geometries/adapted/std_any.hpp>
#include <boost/geometry/geometries/adapted/std_array.hpp>
#include <boost/geometry/geometries/adapted/std_pair_as_segment.hpp>
#include <boost/geometry/geometries/adapted/std_variant.hpp>
#include <boost/geometry/geometries/pointing_segment.hpp>
#include <boost/geometry/geometries/register/box.hpp>
#include <boost/geometry/geometries/register/linestring.hpp>
#include <boost/geometry/geometries/register/multi_linestring.hpp>
#include <boost/geometry/geometries/register/multi_point.hpp>
#include <boost/geometry/geometries/register/multi_polygon.hpp>
#include <boost/geometry/geometries/register/point.hpp>
#include <boost/geometry/geometries/register/ring.hpp>
#include <boost/geometry/geometries/register/segment.hpp>
#include <boost/geometry/index/adaptors/query.hpp>
#include <boost/geometry/index/parameters.hpp>
#include <boost/geometry/io/svg/svg_mapper.hpp>
#include <boost/geometry/io/svg/write_svg.hpp>
#include <boost/geometry/io/svg/write_svg_multi.hpp>
#include <boost/geometry/io/wkt/stream.hpp>
#include <boost/geometry/iterators/concatenate_iterator.hpp>
#include <boost/geometry/iterators/flatten_iterator.hpp>
#include <boost/geometry/iterators/point_reverse_iterator.hpp>
#include <boost/geometry/policies/disjoint_interrupt_policy.hpp>
#include <boost/geometry/policies/is_valid/default_policy.hpp>
#include <boost/geometry/policies/is_valid/failing_reason_policy.hpp>
#include <boost/geometry/policies/is_valid/failure_type_policy.hpp>
#include <boost/geometry/policies/predicate_based_interrupt_policy.hpp>
#include <boost/geometry/policies/relate/intersection_ratios.hpp>
#include <boost/geometry/srs/epsg.hpp>
#include <boost/geometry/srs/esri.hpp>
#include <boost/geometry/srs/iau2000.hpp>
#include <boost/geometry/srs/shared_grids.hpp>
#include <boost/geometry/srs/shared_grids_std.hpp>
#include <boost/geometry/srs/transformation.hpp>
#include <boost/geometry/strategies/agnostic/point_in_poly_oriented_winding.hpp>
#include <boost/geometry/strategies/cartesian/distance_projected_point_ax.hpp>
#include <boost/geometry/strategies/cartesian/turn_in_ring_winding.hpp>
#include <boost/geometry/strategies/concepts/convex_hull_concept.hpp>
#include <boost/geometry/strategies/concepts/segment_intersect_concept.hpp>
#include <boost/geometry/strategies/concepts/simplify_concept.hpp>
#include <boost/geometry/strategies/concepts/within_concept.hpp>
#include <boost/geometry/strategies/default_comparable_distance_result.hpp>
#include <boost/geometry/strategies/distance/backward_compatibility.hpp>
#include <boost/geometry/strategies/geographic/intersection_elliptic.hpp>
#include <boost/geometry/strategies/geographic/mapping_ssf.hpp>
#include <boost/geometry/strategies/relate3/cartesian.hpp>
#include <boost/geometry/strategies/spherical/side_by_cross_track.hpp>
#include <boost/geometry/strategies/transform/srs_transformer.hpp>
#include <boost/geometry/strategy/cartesian/in_circle_robust.hpp>
#include <boost/geometry/strategy/cartesian/precise_area.hpp>
#include <boost/geometry/util/add_const_if_c.hpp>
#include <boost/geometry/util/bare_type.hpp>
#include <boost/geometry/util/closure_as_bool.hpp>
#include <boost/geometry/util/combine_if.hpp>
#include <boost/geometry/util/compress_variant.hpp>
#include <boost/geometry/util/has_infinite_coordinate.hpp>
#include <boost/geometry/util/has_non_finite_coordinate.hpp>
#include <boost/geometry/util/promote_floating_point.hpp>
#include <boost/geometry/util/rational.hpp>
#include <boost/geometry/util/transform_variant.hpp>
#include <boost/geometry/views/enumerate_view.hpp>

export module mcpplibs.mwrap.boost.geometry;

export import mcpplibs.mwrap.boost.algorithm;
export import mcpplibs.mwrap.boost.any;
export import mcpplibs.mwrap.boost.array;
export import mcpplibs.mwrap.boost.assert;
export import mcpplibs.mwrap.boost.concept_check;
export import mcpplibs.mwrap.boost.config;
export import mcpplibs.mwrap.boost.container;
export import mcpplibs.mwrap.boost.core;
export import mcpplibs.mwrap.boost.graph;
export import mcpplibs.mwrap.boost.integer;
export import mcpplibs.mwrap.boost.iterator;
export import mcpplibs.mwrap.boost.math;
export import mcpplibs.mwrap.boost.mp11;
export import mcpplibs.mwrap.boost.multiprecision;
export import mcpplibs.mwrap.boost.polygon;
export import mcpplibs.mwrap.boost.qvm;
export import mcpplibs.mwrap.boost.range;
export import mcpplibs.mwrap.boost.rational;
export import mcpplibs.mwrap.boost.smart_ptr;
export import mcpplibs.mwrap.boost.thread;
export import mcpplibs.mwrap.boost.throw_exception;
export import mcpplibs.mwrap.boost.tokenizer;
export import mcpplibs.mwrap.boost.tuple;
export import mcpplibs.mwrap.boost.type_traits;
export import mcpplibs.mwrap.boost.unordered;
export import mcpplibs.mwrap.boost.utility;
export import mcpplibs.mwrap.boost.variant2;
export import mcpplibs.mwrap.boost.variant;

#include "../generated/exports/geometry.inc"


#if defined(__clang__)
// The GMF's Boost.Container headers (through the rtree's static_vector and
// allocators) bring allocator_traits::construct, which places elements with
// the global operator new(std::size_t, void*, boost_container_new_t). As in
// src/json.cppm: nothing exported names that operator, so clang drops it from
// this module and a consumer's instantiation finds no match; naming it here
// (unexported) keeps it reachable.
namespace mcpplibs::mwrap::boost::geometry_detail {
inline void* container_placement_new(void* p) noexcept {
    return ::operator new(sizeof(int), p, ::boost_container_new_t());
}
}  // namespace mcpplibs::mwrap::boost::geometry_detail
#endif
