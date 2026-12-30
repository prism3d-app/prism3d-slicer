#include "options.hpp"
#include "reader.hpp"
#include "selection.hpp"

#ifdef PRUSA_STOCK_PLAN
#include "stock/wasm.hpp"
#endif

namespace {
using namespace Slic3r;
using prism3d::prusa::config_trace::Reader;
using prism3d::prusa::stock;

char buffer[Reader::capacity];
std::string result;

int read_int(Reader &in, bool nil)
{
    const int sentinel = ConfigOptionIntsNullable::nil_value();
    if (nil)
        return sentinel;
    const int value = in.integer();
    if (value == sentinel)
        throw std::runtime_error("unmarked nil");
    return value;
}

int read_enum(Reader &in, const t_config_enum_values *map)
{
    const int value = in.integer();
    if (!map || std::none_of(map->begin(), map->end(), [=](const auto &e) { return e.second == value; }))
        throw std::runtime_error("unknown enum value");
    return value;
}

template<class Point>
Point read_point(Reader &in)
{
    Point p;
    for (int i = 0; i < p.size(); ++i)
        p[i] = in.real();
    return p;
}

void load_scalar(Reader &in, ConfigOption &opt)
{
    const bool nil = in.nil(opt.nullable());
    switch (opt.type()) {
    case coInt: return opt.setInt(read_int(in, nil));
    case coEnum: return opt.setInt(read_enum(in, dynamic_cast<ConfigOptionEnumGeneric &>(opt).keys_map));
    case coBool: dynamic_cast<ConfigOptionBool &>(opt).value = in.flag(); break;
    case coString: dynamic_cast<ConfigOptionString &>(opt).value = in.text(); break;
    case coFloat: case coPercent:
        if (opt.nullable())
            dynamic_cast<ConfigOptionFloatNullable &>(opt).value = nil ? ConfigOptionFloatNullable::nil_value() : in.real();
        else
            dynamic_cast<ConfigOptionFloat &>(opt).value = in.real();
        break;
    case coFloatOrPercent: {
        auto &v = dynamic_cast<ConfigOptionFloatOrPercent &>(opt);
        v.value = in.real();
        v.percent = in.flag();
        break;
    }
    case coPoint: dynamic_cast<ConfigOptionPoint &>(opt).value = read_point<Vec2d>(in); break;
    case coPoint3: dynamic_cast<ConfigOptionPoint3 &>(opt).value = read_point<Vec3d>(in); break;
    default: throw std::runtime_error("unsupported scalar");
    }
}

template<class T, class Read>
void load(Reader &in, ConfigOption &opt, Read read)
{
    in.vector(dynamic_cast<ConfigOptionVector<T> &>(opt).values, opt.nullable(), read);
}

void load_vector(Reader &in, ConfigOption &opt)
{
    switch (opt.type()) {
    case coInts:
        return load<int>(in, opt, [&](bool nil) { return read_int(in, nil); });
    case coEnums:
        return load<int>(in, opt, [&](bool) {
            return read_enum(in, dynamic_cast<ConfigOptionEnumsGeneric &>(opt).keys_map);
        });
    case coBools:
        return load<unsigned char>(in, opt, [&](bool nil) {
            return nil ? ConfigOptionBoolsNullable::nil_value() : static_cast<unsigned char>(in.flag());
        });
    case coFloats: case coPercents:
        return load<double>(in, opt, [&](bool nil) {
            return nil ? ConfigOptionFloatsNullable::nil_value() : in.real();
        });
    case coFloatsOrPercents:
        return load<FloatOrPercent>(in, opt, [&](bool nil) {
            return nil ? ConfigOptionFloatsOrPercentsNullable::nil_value() : FloatOrPercent{in.real(), in.flag()};
        });
    case coStrings: return load<std::string>(in, opt, [&](bool) { return in.text(); });
    case coPoints: return load<Vec2d>(in, opt, [&](bool) { return read_point<Vec2d>(in); });
    default: throw std::runtime_error("unsupported vector");
    }
}

void apply_settings(Reader &in, DynamicPrintConfig &config)
{
    in.settings(374, [&](const std::string &key) {
        // Create from Prusa's definition, not the incoming type tag.
        auto &opt = *config.option_throw(key, true);
        in.expect(opt.type(), opt.nullable());
        if (opt.is_vector())
            load_vector(in, opt);
        else
            load_scalar(in, opt);
    });
}

bool matches(const DynamicPrintConfig &config, unsigned selection)
{
    const auto &filaments = config.option_throw<const ConfigOptionStrings>("filament_settings_id")->values;
    const auto &nozzles = config.option_throw<const ConfigOptionFloats>("nozzle_diameter")->values;
    if (filaments.size() != 1 || nozzles.size() != 1 || nozzles.front() != 0.4)
        return false;
    const prism3d::prusa::Presets resolved{
        config.option_throw<const ConfigOptionString>("printer_model")->value,
        config.option_throw<const ConfigOptionString>("printer_settings_id")->value,
        config.option_throw<const ConfigOptionString>("print_settings_id")->value,
        filaments.front()
    };
    return resolved == stock.at(selection / 2) &&
           config.option_throw("printer_technology")->getInt() == ptFFF &&
           config.option_throw<const ConfigOptionStrings>("post_process")->values.empty() &&
           config.option_throw<const ConfigOptionBool>("binary_gcode")->value == bool(selection % 2);
}

bool configure(DynamicPrintConfig &config, unsigned selection, size_t size)
{
    Reader in({buffer, size});
    apply_settings(in, config);
    std::memset(buffer, 0, size);
    if (!matches(config, selection))
        return false;
    config.normalize_fdm();
    return config.validate().empty();
}

void observe(Record &out, const DynamicPrintConfig &config)
{
    out.options(config.keys(), [&](const auto &key) {
        const auto &opt = *config.option_throw(key);
        out.word(opt.type());
        out.word(opt.nullable());
        if (opt.is_vector())
            vector_option(out, dynamic_cast<const ConfigOptionVectorBase &>(opt));
        else
            scalar(out, opt);
    });
}
} // namespace

extern "C" {
char *input() { return buffer; }
const char *output() { return result.empty() ? nullptr : result.data(); }

// Both entries require independent envelope and settings verification.
#ifdef PRUSA_STOCK_PLAN
int exercise(unsigned code, size_t size, size_t limit)
{
    namespace fixture = prism3d::prusa::stock_plan;
    result.clear();
    const fixture::Request request{code};
    if (!request.valid() || !size || size > sizeof(buffer) || limit > fixture::limit)
        return -1;
    try {
        const std::string expected(buffer, size);
        DynamicPrintConfig config;
        if (!configure(config, request.selection(), size))
            return -1;
        Record observed;
        observe(observed, config);
        if (observed.data() != expected)
            return -1;
        return fixture::plan(request, config, limit, result);
    } catch (...) {
        return -1;
    }
}
#else
int exercise(unsigned selection, size_t size, size_t limit)
{
    result.clear();
    if (selection >= 2 * stock.size() || !size || size > sizeof(buffer) || limit > sizeof(buffer))
        return -1;
    try {
        DynamicPrintConfig config;
        if (!configure(config, selection, size))
            return -1;
        Record observed;
        observe(observed, config);
        if (observed.data().size() > limit)
            return -2;
        result = observed.data();
        return int(result.size());
    } catch (...) {
        return -1;
    }
}
#endif
}
