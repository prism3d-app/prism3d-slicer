#include "extensions.hpp"
#include "../conformance.hpp"

#include <cstring>
#include <stdexcept>

namespace {
using namespace fixture;
using testing::Host;

void require(bool valid)
{
    if (!valid)
        throw std::runtime_error("Adapter contract failed");
}

const float points[9] = {0, 0, 0, 1, 0, 0, 0, 1, 0};
const Input input{{Part{{points, 9, {0, -2, 0, 30.25, 1, 0, 0, 4, 0, 0, 1, 0}}}}, 200};

template<class Binding, class Coordinates = Millimetres>
void suite()
{
    auto unsupported = input;
    unsupported.spacing = 0;
    const std::int32_t expected[] = {28250, 30250, 200};
    testing::conformance<Binding, Coordinates>(input, unsupported, sizeof(expected),
        [] { return active == 0; },
        [&](const auto &bytes) { return !std::memcmp(bytes.data(), expected, sizeof(expected)); });
}

struct Interrupted : Default {
    template<class Check>
    bool slice(Check check)
    {
        require(!check());
        throw std::runtime_error("native exception");
    }
};

struct Stubborn : Default {
    inline static Host *host = nullptr;

    template<class Check>
    bool slice(Check check)
    {
        host->failure = OutputError::access_denied;
        check(); // An upstream that consumes the stop request and continues.
        return true;
    }
};

struct RevokedOnClose : Default {
    inline static Host *host = nullptr;
    ~RevokedOnClose() { host->failure = OutputError::access_denied; }
};

struct InvalidSetup : Default {
    bool setup(const Input &) { return false; }
};

struct FailedSlice : Default {
    template<class Check>
    bool slice(Check) { return false; }
};

struct FaultyExporter : Default {
    template<class Write>
    bool export_to(Write write)
    {
        write("ok", 2);
        write("too large", 9);
        return true;
    }
};
} // namespace

int main()
{
    suite<Default>();
    suite<Integer, Microns>();
    try {
        suite<Integer, Broken>();
        return 1;
    } catch (const std::runtime_error &error) {
        require(std::string(error.what()) == "wrong control output");
    }
    Host host;
    auto bad = input;
    bad.parts[0].geometry.floats = 8;
    require(std::get<BindingError>(run<Default>(bad, 12, host)) == BindingError::model);
    Stubborn::host = &host;
    RevokedOnClose::host = &host;
    require(std::get<OutputError>(run<Stubborn>(input, 12, host)) == OutputError::access_denied);
    require(std::get<OutputError>(run<RevokedOnClose>(input, 12, host)) == OutputError::access_denied);
    require(std::get<BindingError>(run<InvalidSetup>(input, 12, host)) == BindingError::setup);
    require(std::get<BindingError>(run<FailedSlice>(input, 12, host)) == BindingError::slice);
    require(active == 0);
    require(std::get<OutputError>(run<FaultyExporter>(input, 3, host)) == OutputError::limit_exceeded);
    try {
        (void)run<Interrupted>(input, 12, host);
        return 1;
    } catch (const std::runtime_error &error) {
        require(std::string(error.what()) == "native exception" && active == 0);
    }
    suite<Default>();
}
