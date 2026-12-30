#pragma once

#include "record.hpp"
#include <libslic3r/PrintConfig.hpp>

namespace {
namespace native = Slic3r;
using prism3d::prusa::config_trace::Record;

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
} // namespace
