// mcpplibs.mwrap.boost.graph — module facade over generated/exports/graph.inc
// (hand-maintained; tools/gen_exports.py --check verifies its GMF include set)
module;
#include <boost/graph/adj_list_serialize.hpp>
#include <boost/graph/adj_matrix_serialize.hpp>
#include <boost/graph/adjacency_list_io.hpp>
#include <boost/graph/astar_search.hpp>
#include <boost/graph/bc_clustering.hpp>
#include <boost/graph/bipartite.hpp>
#include <boost/graph/boyer_myrvold_planar_test.hpp>
#include <boost/graph/boykov_kolmogorov_max_flow.hpp>
#include <boost/graph/bron_kerbosch_all_cliques.hpp>
#include <boost/graph/chrobak_payne_drawing.hpp>
#include <boost/graph/circle_layout.hpp>
#include <boost/graph/closeness_centrality.hpp>
#include <boost/graph/clustering_coefficient.hpp>
#include <boost/graph/core_numbers.hpp>
#include <boost/graph/create_condensation_graph.hpp>
#include <boost/graph/csr_graph_serialize.hpp>
#include <boost/graph/cycle_canceling.hpp>
#include <boost/graph/dag_shortest_paths.hpp>
#include <boost/graph/degree_centrality.hpp>
#include <boost/graph/dijkstra_shortest_paths_no_color_map.hpp>
#include <boost/graph/dimacs.hpp>
#include <boost/graph/directed_graph.hpp>
#include <boost/graph/dominator_tree.hpp>
#include <boost/graph/eccentricity.hpp>
#include <boost/graph/edge_coloring.hpp>
#include <boost/graph/edge_connectivity.hpp>
#include <boost/graph/edge_list.hpp>
#include <boost/graph/erdos_renyi_generator.hpp>
#include <boost/graph/floyd_warshall_shortest.hpp>
#include <boost/graph/fruchterman_reingold.hpp>
#include <boost/graph/geodesic_distance.hpp>
#include <boost/graph/graph_archetypes.hpp>
#include <boost/graph/graph_stats.hpp>
#include <boost/graph/graphml.hpp>
#include <boost/graph/graphviz.hpp>
#include <boost/graph/grid_graph.hpp>
#include <boost/graph/gursoy_atun_layout.hpp>
#include <boost/graph/hawick_circuits.hpp>
#include <boost/graph/howard_cycle_ratio.hpp>
#include <boost/graph/incremental_components.hpp>
#include <boost/graph/is_kuratowski_subgraph.hpp>
#include <boost/graph/is_straight_line_drawing.hpp>
#include <boost/graph/kamada_kawai_spring_layout.hpp>
#include <boost/graph/king_ordering.hpp>
#include <boost/graph/kruskal_min_spanning_tree.hpp>
#include <boost/graph/labeled_graph.hpp>
#include <boost/graph/louvain_clustering.hpp>
#include <boost/graph/make_biconnected_planar.hpp>
#include <boost/graph/make_connected.hpp>
#include <boost/graph/make_maximal_planar.hpp>
#include <boost/graph/matrix_as_graph.hpp>
#include <boost/graph/maximum_weighted_matching.hpp>
#include <boost/graph/mesh_graph_generator.hpp>
#include <boost/graph/metis.hpp>
#include <boost/graph/metric_tsp_approx.hpp>
#include <boost/graph/minimum_degree_ordering.hpp>
#include <boost/graph/neighbor_bfs.hpp>
#include <boost/graph/page_rank.hpp>
#include <boost/graph/parallel/process_group.hpp>
#include <boost/graph/parallel/simple_trigger.hpp>
#include <boost/graph/planar_canonical_ordering.hpp>
#include <boost/graph/plod_generator.hpp>
#include <boost/graph/point_traits.hpp>
#include <boost/graph/profile.hpp>
#include <boost/graph/property_iter_range.hpp>
#include <boost/graph/push_relabel_max_flow.hpp>
#include <boost/graph/r_c_shortest_paths.hpp>
#include <boost/graph/random_layout.hpp>
#include <boost/graph/random_spanning_tree.hpp>
#include <boost/graph/read_dimacs.hpp>
#include <boost/graph/rmat_graph_generator.hpp>
#include <boost/graph/sequential_vertex_coloring.hpp>
#include <boost/graph/simple_point.hpp>
#include <boost/graph/small_world_generator.hpp>
#include <boost/graph/smallest_last_ordering.hpp>
#include <boost/graph/ssca_graph_generator.hpp>
#include <boost/graph/st_connected.hpp>
#include <boost/graph/stoer_wagner_min_cut.hpp>
#include <boost/graph/successive_shortest_path_nonnegative_weights.hpp>
#include <boost/graph/tiernan_all_cycles.hpp>
#include <boost/graph/transitive_closure.hpp>
#include <boost/graph/transitive_reduction.hpp>
#include <boost/graph/two_graphs_common_spanning_trees.hpp>
#include <boost/graph/undirected_graph.hpp>
#include <boost/graph/vector_as_graph.hpp>
#include <boost/graph/vertex_and_edge_range.hpp>
#include <boost/graph/vf2_sub_graph_iso.hpp>
#include <boost/graph/wavefront.hpp>
#include <boost/graph/write_dimacs.hpp>

export module mcpplibs.mwrap.boost.graph;

export import mcpplibs.mwrap.boost.algorithm;
export import mcpplibs.mwrap.boost.any;
export import mcpplibs.mwrap.boost.array;
export import mcpplibs.mwrap.boost.assert;
export import mcpplibs.mwrap.boost.bimap;
export import mcpplibs.mwrap.boost.concept_check;
export import mcpplibs.mwrap.boost.config;
export import mcpplibs.mwrap.boost.container_hash;
export import mcpplibs.mwrap.boost.conversion;
export import mcpplibs.mwrap.boost.core;
export import mcpplibs.mwrap.boost.function;
export import mcpplibs.mwrap.boost.int128;
export import mcpplibs.mwrap.boost.integer;
export import mcpplibs.mwrap.boost.iterator;
export import mcpplibs.mwrap.boost.lexical_cast;
export import mcpplibs.mwrap.boost.math;
export import mcpplibs.mwrap.boost.move;
export import mcpplibs.mwrap.boost.mp11;
export import mcpplibs.mwrap.boost.multi_index;
export import mcpplibs.mwrap.boost.multiprecision;
export import mcpplibs.mwrap.boost.numeric;
export import mcpplibs.mwrap.boost.optional;
export import mcpplibs.mwrap.boost.property_map;
export import mcpplibs.mwrap.boost.property_tree;
export import mcpplibs.mwrap.boost.random;
export import mcpplibs.mwrap.boost.range;
export import mcpplibs.mwrap.boost.serialization;
export import mcpplibs.mwrap.boost.smart_ptr;
export import mcpplibs.mwrap.boost.throw_exception;
export import mcpplibs.mwrap.boost.tuple;
export import mcpplibs.mwrap.boost.type_traits;
export import mcpplibs.mwrap.boost.unordered;
export import mcpplibs.mwrap.boost.utility;
export import mcpplibs.mwrap.boost.version;

#include "../generated/exports/graph.inc"

