#include "selection.hpp"

#include <cassert>

using namespace prism3d::prusa;

// Selection tests only: no mock slicer and no output bytes.
int main()
{
    const Part part{{nullptr, 0, {}}, "object", "part", 0};
    for (const auto &selection : stock) {
        const Plate control{selection, Format::gcode, 400, {0}, {part}};
        assert(supported(control));
        auto plate = control;
        plate.format = Format::bgcode;
        assert(supported(plate));
        plate.format = static_cast<Format>(-1);
        assert(!supported(plate));
        plate = control;
        plate.nozzle_microns = 600;
        assert(!supported(plate));
        plate = control;
        plate.tools = {1};
        assert(!supported(plate));
        plate.tools = {0, 0};
        assert(!supported(plate));
        plate = control;
        plate.parts[0].material = 1;
        assert(!supported(plate));
        plate = control;
        plate.parts.push_back(part);
        assert(!supported(plate));
        for (const auto &other : stock) {
            if (selection.model == other.model)
                continue;
            plate = control;
            plate.presets.process = other.process;
            assert(!supported(plate));
            plate = control;
            plate.presets.printer = other.printer;
            assert(!supported(plate));
            plate = control;
            plate.presets.filament = other.filament;
            assert(!supported(plate));
        }
        assert(supported(control));
    }
}
