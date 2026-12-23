// mcpplibs.mwrap.boost.concept_check smoke — concept classes + function_requires
#include "test_assert.hpp"
import std;
import mcpplibs.mwrap.boost.concept_check;

int main() {
    boost::function_requires<boost::DefaultConstructibleConcept<int>>();
    boost::function_requires<boost::AssignableConcept<int>>();
    boost::function_requires<boost::CopyConstructibleConcept<int>>();
    boost::function_requires<boost::EqualityComparableConcept<int>>();
    boost::function_requires<boost::LessThanComparableConcept<int>>();
    boost::function_requires<boost::SignedIntegerConcept<int>>();
    boost::function_requires<boost::RandomAccessIteratorConcept<int*>>();
    boost::function_requires<boost::ForwardIteratorConcept<std::vector<int>::iterator>>();
    boost::function_requires<boost::BidirectionalIteratorConcept<std::list<int>::iterator>>();
    // boost/concept_archetype.hpp is Boost.ConceptCheck's: the archetypes the
    // concept classes are checked against.
    boost::function_requires<boost::DefaultConstructibleConcept<
        boost::default_constructible_archetype<>>>();
    boost::function_requires<boost::EqualityComparableConcept<
        boost::equality_comparable_archetype<>>>();
    boost::function_requires<boost::InputIteratorConcept<
        boost::input_iterator_archetype<int>>>();
    static_assert(std::is_base_of_v<boost::null_archetype<>,
                                    boost::assignable_archetype<>>);
    return 0;
}
