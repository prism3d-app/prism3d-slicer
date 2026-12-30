#include "binding.hpp"
#include "options.hpp"

#include <fstream>
#include <iostream>

namespace {
using namespace prism3d::prusa;
using config_trace::Record;

void observe(Record &out, const Plate &plate)
{
    native::DynamicPrintConfig config;
    const bool binary = plate.format == Format::bgcode;
    if (!supported(plate) || !configure(plate, config) || config.opt_bool("binary_gcode") != binary)
        throw std::runtime_error("stock configuration refused");
    const auto &p = plate.presets;
    out.text(p.model);
    out.text(p.printer);
    out.text(p.process);
    out.text(p.filament);
    out.word(binary);
    out.options(config.keys(), [&](const auto &key) {
        const auto &opt = *config.option_throw(key);
        out.word(opt.type());
        out.word(opt.nullable());
        if (opt.is_vector())
            vector_option(out, dynamic_cast<const native::ConfigOptionVectorBase &>(opt));
        else
            scalar(out, opt);
    });
}
} // namespace

int main()
try {
    tbb::global_control serial{tbb::global_control::max_allowed_parallelism, 1};
    // Only selection and configuration are exercised. No mesh or Print.
    const Part part{{nullptr, 0, {}}, "object", "part", 0};
    Plate invalid{stock.at(1), Format::gcode, 400, {0}, {part}};
    invalid.presets.filament = "Prusament PLA @HF0.4";
    native::DynamicPrintConfig rejected;
    if (supported(invalid) || configure(invalid, rejected))
        throw std::runtime_error("accepted incompatible MK4S default");

    Record out;
    out.text("prusa-config-v1");
    out.count(stock.size() * 2);
    for (const auto &p : stock)
        for (const auto format : {Format::gcode, Format::bgcode})
            observe(out, {p, format, 400, {0}, {part}});

    std::ofstream file("/tmp/stock.configs", std::ios::binary);
    file.write(out.data().data(), out.data().size());
    file.close();
    return file.good() ? 0 : 1;
} catch (const std::exception &error) {
    std::cerr << "configuration observation failed: " << error.what() << '\n';
    return 1;
}
