// mcpplibs.mwrap.boost.numeric — module facade over generated/exports/numeric.inc
// (hand-maintained; tools/gen_exports.py --check verifies its GMF include set)
module;
#include <boost/numeric/conversion/bounds.hpp>
#include <boost/numeric/conversion/cast.hpp>
#include <boost/numeric/conversion/int_float_mixture.hpp>
#include <boost/numeric/conversion/int_float_mixture_enum.hpp>
#include <boost/numeric/conversion/is_subranged.hpp>
#include <boost/numeric/conversion/sign_mixture.hpp>
#include <boost/numeric/conversion/sign_mixture_enum.hpp>
#include <boost/numeric/conversion/udt_builtin_mixture.hpp>
#include <boost/numeric/conversion/udt_builtin_mixture_enum.hpp>
#include <boost/numeric/interval/compare/tribool.hpp>
#include <boost/numeric/interval/ext/integer.hpp>
#include <boost/numeric/interval/io.hpp>
#include <boost/numeric/interval/limits.hpp>
#include <boost/numeric/odeint.hpp>
#include <boost/numeric/odeint/algebra/fusion_algebra_dispatcher.hpp>
#include <boost/numeric/odeint/external/openmp/openmp_nested_algebra.hpp>
#include <boost/numeric/odeint/external/openmp/openmp_range_algebra.hpp>
#include <boost/numeric/odeint/iterator/integrate/integrate.hpp>
#include <boost/numeric/odeint/iterator/integrate/integrate_const.hpp>
#include <boost/numeric/odeint/iterator/integrate/integrate_n_steps.hpp>
#include <boost/numeric/odeint/iterator/integrate/integrate_times.hpp>
#include <boost/numeric/odeint/iterator/integrate/observer_collection.hpp>
#include <boost/numeric/odeint/iterator/n_step_iterator.hpp>
#include <boost/numeric/odeint/iterator/n_step_time_iterator.hpp>
#include <boost/numeric/odeint/iterator/times_iterator.hpp>
#include <boost/numeric/odeint/iterator/times_time_iterator.hpp>
#include <boost/numeric/odeint/tools/traits.hpp>
#include <boost/numeric/odeint/util/split.hpp>
#include <boost/numeric/odeint/util/split_adaptor.hpp>
#include <boost/numeric/ublas/assignment.hpp>
#include <boost/numeric/ublas/banded.hpp>
#include <boost/numeric/ublas/blas.hpp>
#include <boost/numeric/ublas/doxydoc.hpp>
#include <boost/numeric/ublas/experimental/sparse_view.hpp>
#include <boost/numeric/ublas/hermitian.hpp>
#include <boost/numeric/ublas/io.hpp>
#include <boost/numeric/ublas/matrix_vector.hpp>
#include <boost/numeric/ublas/operation_blocked.hpp>
#include <boost/numeric/ublas/operation_sparse.hpp>
#include <boost/numeric/ublas/operations.hpp>
#include <boost/numeric/ublas/symmetric.hpp>
#include <boost/numeric/ublas/tensor.hpp>
#include <boost/numeric/ublas/tensor/algorithms.hpp>
#include <boost/numeric/ublas/tensor/concepts.hpp>
#include <boost/numeric/ublas/tensor/expression.hpp>
#include <boost/numeric/ublas/tensor/expression_evaluation.hpp>
#include <boost/numeric/ublas/tensor/extents.hpp>
#include <boost/numeric/ublas/tensor/extents/extents_base.hpp>
#include <boost/numeric/ublas/tensor/extents/extents_dynamic_size.hpp>
#include <boost/numeric/ublas/tensor/extents/extents_functions.hpp>
#include <boost/numeric/ublas/tensor/extents/extents_static.hpp>
#include <boost/numeric/ublas/tensor/extents/extents_static_functions.hpp>
#include <boost/numeric/ublas/tensor/extents/extents_static_size.hpp>
#include <boost/numeric/ublas/tensor/fixed_rank_strides.hpp>
#include <boost/numeric/ublas/tensor/function/conj.hpp>
#include <boost/numeric/ublas/tensor/function/imag.hpp>
#include <boost/numeric/ublas/tensor/function/init.hpp>
#include <boost/numeric/ublas/tensor/function/inner_prod.hpp>
#include <boost/numeric/ublas/tensor/function/norm.hpp>
#include <boost/numeric/ublas/tensor/function/outer_prod.hpp>
#include <boost/numeric/ublas/tensor/function/real.hpp>
#include <boost/numeric/ublas/tensor/function/reshape.hpp>
#include <boost/numeric/ublas/tensor/function/tensor_times_matrix.hpp>
#include <boost/numeric/ublas/tensor/function/tensor_times_tensor.hpp>
#include <boost/numeric/ublas/tensor/function/tensor_times_vector.hpp>
#include <boost/numeric/ublas/tensor/function/trans.hpp>
#include <boost/numeric/ublas/tensor/functions.hpp>
#include <boost/numeric/ublas/tensor/index.hpp>
#include <boost/numeric/ublas/tensor/index_functions.hpp>
#include <boost/numeric/ublas/tensor/layout.hpp>
#include <boost/numeric/ublas/tensor/multiplication.hpp>
#include <boost/numeric/ublas/tensor/operators_arithmetic.hpp>
#include <boost/numeric/ublas/tensor/operators_comparison.hpp>
#include <boost/numeric/ublas/tensor/ostream.hpp>
#include <boost/numeric/ublas/tensor/tags.hpp>
#include <boost/numeric/ublas/tensor/tensor.hpp>
#include <boost/numeric/ublas/tensor/tensor/tensor_core.hpp>
#include <boost/numeric/ublas/tensor/tensor/tensor_dynamic.hpp>
#include <boost/numeric/ublas/tensor/tensor/tensor_engine.hpp>
#include <boost/numeric/ublas/tensor/tensor/tensor_static.hpp>
#include <boost/numeric/ublas/tensor/tensor/tensor_static_rank.hpp>
#include <boost/numeric/ublas/tensor/traits/basic_type_traits.hpp>
#include <boost/numeric/ublas/tensor/traits/storage_traits.hpp>
#include <boost/numeric/ublas/tensor/type_traits.hpp>
#include <boost/numeric/ublas/traits/c_array.hpp>
#include <boost/numeric/ublas/vector_of_vector.hpp>

export module mcpplibs.mwrap.boost.numeric;

export import mcpplibs.mwrap.boost.assert;
export import mcpplibs.mwrap.boost.concept_check;
export import mcpplibs.mwrap.boost.config;
export import mcpplibs.mwrap.boost.core;
export import mcpplibs.mwrap.boost.iterator;
export import mcpplibs.mwrap.boost.lexical_cast;
export import mcpplibs.mwrap.boost.logic;
export import mcpplibs.mwrap.boost.math;
export import mcpplibs.mwrap.boost.multi_array;
export import mcpplibs.mwrap.boost.range;
export import mcpplibs.mwrap.boost.serialization;
export import mcpplibs.mwrap.boost.type_traits;
export import mcpplibs.mwrap.boost.units;
export import mcpplibs.mwrap.boost.utility;

#include "../generated/exports/numeric.inc"

