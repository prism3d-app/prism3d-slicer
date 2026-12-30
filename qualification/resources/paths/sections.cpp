// Linux microbenchmark, not the native export oracle. Link with --wrap=_Znwm
// to count scalar operator new calls within generateToolpaths only.
#include "libslic3r/Arachne/BeadingStrategy/BeadingStrategyFactory.hpp"
#include "libslic3r/Arachne/SkeletalTrapezoidation.hpp"
#include "libslic3r/meter.hpp"

#include <boost/log/expressions.hpp>
#include <boost/log/trivial.hpp>
#include <chrono>
#include <cmath>
#include <iostream>
#include <stdexcept>

using namespace Slic3r;
using namespace Slic3r::Arachne;
using Clock = std::chrono::steady_clock;

extern "C" void enable_reuse();
extern "C" int reuse_hits();
extern "C" void *__real__Znwm(std::size_t);
static std::size_t allocations = 0;

extern "C" void *__wrap__Znwm(std::size_t bytes)
{
    ++allocations;
    return __real__Znwm(bytes);
}

// XY rings from fixtures.mjs, before slice preparation or profile handling.
static Polygons section(int copy)
{
    Polygons ring(1);
    for (int i = 0; i < 112; ++i) {
        const double angle = i * 2 * M_PI / 112;
        const float x = 50 + copy % 3 * 75 + (29 + i % 2) * std::cos(angle);
        const float y = 50 + copy / 3 * 75 + (29 + i % 2) * std::sin(angle);
        ring.front().points.emplace_back(scaled<coord_t>(x), scaled<coord_t>(y));
    }
    return ring;
}

static void dump(const std::vector<VariableWidthLines> &paths)
{
    if (paths.empty()) throw std::runtime_error("Expected nonempty section paths");
    std::cout << "paths " << paths.size() << '\n';
    for (const auto &inset : paths) {
        std::cout << "lines " << inset.size() << '\n';
        for (const auto &line : inset) {
            std::cout << line.inset_idx << ' ' << line.is_odd << ' ' << line.is_closed << ' ' << line.size() << '\n';
            for (const auto &j : line)
                std::cout << j.x() << ' ' << j.y() << ' ' << j.w << ' ' << j.perimeter_index << '\n';
        }
    }
}

struct Measurement {
    Clock::duration elapsed{};
    std::size_t calls = 0, news = 0;

    void run(const Polygons &polys, int walls)
    {
        const auto strategy = BeadingStrategyFactory::makeStrategy(
            380000, 410000, 400000, M_PI / 18, true, 340000, 100000, 0.6, 0.75, 2 * walls);
        SkeletalTrapezoidation graph(polys, *strategy, strategy->getTransitioningAngle(),
                                     800000, 100000000, 100000, 400000);
        std::vector<VariableWidthLines> paths;
        const auto before = allocations;
        const auto start = Clock::now();
        graph.generateToolpaths(paths);
        elapsed += Clock::now() - start;
        news += allocations - before;
        ++calls;
        dump(paths);
    }
};

int main()
{
    std::ios::sync_with_stdio(false);
    boost::log::core::get()->set_filter(boost::log::trivial::severity >= boost::log::trivial::warning);
    meter::in_perimeters = true;
    enable_reuse();
    Measurement result;
    for (int layer = 0; layer < 700; ++layer) {
        for (int copy = 0; copy < 9; ++copy) {
            const auto polys = section(copy);
            result.run(polys, 1);
            if (layer < 699) result.run(polys, 2);
        }
    }
    std::cerr << result.calls << " calls, " << reuse_hits() << " hits, " << result.news << " new, "
              << std::chrono::duration<double>(result.elapsed).count() << " s\n";
    return std::cout.flush() && reuse_hits() == 6291 ? 0 : 1;
}
