#include "binding.hpp"
#include "record.hpp"

#include <fstream>
#include <iostream>

namespace {
using namespace prism3d::prusa;
using config_trace::Record;

// ConfigOption::serialize() can round doubles and flattens vectors into
// delimited text. Read the typed storage, including per-element nil flags.
void scalar(Record &out, const native::ConfigOption &opt)
{
    using namespace Slic3r;
    const bool nil = opt.nullable() && opt.is_nil();
    out.word(nil);
    if (nil) {
        if (opt.type() == coInt || opt.type() == coFloat || opt.type() == coPercent)
            return;
        throw std::runtime_error("unknown nullable scalar option");
    }
    switch (opt.type()) {
    case coInt: case coEnum: return out.word(opt.getInt());
    case coBool: return out.word(opt.getBool());
    case coFloat: case coPercent: return out.real(opt.getFloat());
    case coFloatOrPercent: return out.relative(dynamic_cast<const ConfigOptionFloatOrPercent &>(opt));
    case coString: return out.text(dynamic_cast<const ConfigOptionString &>(opt).value);
    case coPoint: {
        const auto &p = dynamic_cast<const ConfigOptionPoint &>(opt).value;
        out.real(p.x());
        return out.real(p.y());
    }
    case coPoint3: {
        const auto &p = dynamic_cast<const ConfigOptionPoint3 &>(opt).value;
        out.real(p.x());
        out.real(p.y());
        return out.real(p.z());
    }
    default: throw std::runtime_error("unknown scalar option");
    }
}

template<class T>
const auto &values(const native::ConfigOptionVectorBase &opt)
{
    return dynamic_cast<const native::ConfigOptionVector<T> &>(opt).values;
}

void vector_option(Record &out, const native::ConfigOptionVectorBase &opt)
{
    using namespace Slic3r;
    switch (opt.type()) {
    case coInts: case coEnums:
        return out.vector(opt, opt.getInts(), [&](int v) { out.word(v); });
    case coBools:
        return out.vector(opt, values<unsigned char>(opt), [&](unsigned char v) { out.word(v); });
    case coFloats: case coPercents:
        return out.vector(opt, values<double>(opt), [&](double v) { out.real(v); });
    case coFloatsOrPercents:
        return out.vector(opt, values<FloatOrPercent>(opt), [&](const auto &v) { out.relative(v); });
    case coStrings:
        return out.vector(opt, values<std::string>(opt), [&](const auto &v) { out.text(v); });
    case coPoints:
        return out.vector(opt, values<Vec2d>(opt), [&](const auto &p) {
            out.real(p.x());
            out.real(p.y());
        });
    default: throw std::runtime_error("unknown vector option");
    }
}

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
