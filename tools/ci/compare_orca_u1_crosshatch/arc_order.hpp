#pragma once
#include <algorithm>
#include <vector>

namespace u1 {

template<class Iterator>
void insertion_order(Iterator begin, Iterator end)
{
    for (auto i = begin; i != end; ++i)
        for (auto j = i; j != begin && j->arc_length < j[-1].arc_length; --j)
            std::iter_swap(j, j - 1);
}

// For finite arc lengths, reproduce the pinned Linux partition order before
// the stable small-range finish. Equal keys can compete for the same endpoint.
template<class Iterator>
void order_range(Iterator begin, Iterator end, unsigned depth)
{
    auto shorter = [](const auto &a, const auto &b) { return a.arc_length < b.arc_length; };
    const auto size = end - begin;
    if (size <= 16) {
        insertion_order(begin, end);
        return;
    }
    if (!depth) {
        // Bound recursion even on adversarial inputs. Not a claim of parity
        // with libstdc++'s heap fallback for ties at this depth.
        std::stable_sort(begin, end, shorter);
        return;
    }

    // Median of second, middle and last, preferring later positions first
    // when ranking equal samples. Move it out of the partition scan.
    Iterator sample[] = {begin + 1, begin + size / 2, end - 1};
    std::sort(sample, sample + 3, [](Iterator a, Iterator b) {
        return a->arc_length == b->arc_length ? a > b : a->arc_length < b->arc_length;
    });
    std::iter_swap(begin, sample[1]);
    auto left = begin + 1, right = end - 1;
    while (left <= right) {
        if (shorter(*left, *begin))
            ++left;
        else if (shorter(*begin, *right))
            --right;
        else if (left == right)
            break;
        else
            std::iter_swap(left++, right--);
    }
    order_range(begin, left, depth - 1);
    order_range(left, end, depth - 1);
}

template<class Arc>
void order_arcs(std::vector<Arc> &arcs)
{
    unsigned depth = 0;
    for (auto n = arcs.size(); n > 1; n /= 2)
        depth += 2;
    order_range(arcs.begin(), arcs.end(), depth);
}

} // namespace u1
