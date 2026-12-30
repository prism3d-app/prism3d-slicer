#include "reader.hpp"
#include "record.hpp"

#include <cassert>

using namespace prism3d::prusa::config_trace;

template<class Action>
void rejects(Action action)
{
    try {
        action();
        assert(false);
    } catch (const std::runtime_error &) {
    } catch (const std::length_error &) {}
}

void round_trip()
{
    Record record;
    const std::string opaque("text\0\n", 6);
    record.options({"text", "ratio"}, [&](const std::string &key) {
        if (key == "ratio") {
            record.word(0x4005);
            record.word(1);
            record.count(2);
            record.word(1);
            record.word(0);
            record.real(0.125);
            record.word(1);
        } else {
            record.word(3);
            record.word(0);
            record.word(0);
            record.text(opaque);
        }
    });
    Reader in(record.data());
    in.settings(2, [&](const std::string &key) {
        if (key == "ratio") {
            in.expect(0x4005, true);
            std::vector<double> result{42};
            in.vector(result, true, [&](bool nil) {
                if (nil)
                    return -1.;
                auto value = in.real();
                assert(in.flag());
                return value;
            });
            assert((result == std::vector<double>{-1., 0.125}));
        } else {
            in.expect(3, false);
            assert(!in.nil(false));
            assert(in.text() == opaque);
        }
    });
}

void framing()
{
    const auto skip = [](const auto &) {};
    for (const auto &last : {"a", "b"}) {
        Record r;
        r.count(2);
        r.text("b");
        r.text(last);
        rejects([&] { Reader(r.data()).settings(2, skip); });
    }
    Record r;
    r.count(1);
    r.text("key");
    rejects([&] { Reader(r.data()).settings(374, skip); });
    for (size_t i = 0; i < r.data().size(); ++i)
        rejects([&] { Reader(std::string_view(r.data()).substr(0, i)).settings(1, skip); });
    r.word(0);
    rejects([&] { Reader(r.data()).settings(1, skip); });
    rejects([] { Reader{std::string(Reader::capacity + 1, 'x')}; });
}

void type_checks()
{
    Record r;
    r.word(1);
    r.word(0);
    rejects([&] { Reader(r.data()).expect(2, false); });
    rejects([&] { Reader(r.data()).expect(1, true); });
    rejects([&] { Reader(r.data()).nil(false); });
    Record invalid;
    invalid.word(UINT32_MAX);
    invalid.word(0x7ff00000);
    assert(Reader(invalid.data()).integer() == -1);
    rejects([&] { Reader(invalid.data()).real(); });
    rejects([&] { Reader(invalid.data()).text(); });
    rejects([&] { Reader(invalid.data()).flag(); });
    std::vector<int> values;
    rejects([&] { Reader(invalid.data()).vector(values, true, [](bool) { return 0; }); });
    assert(values.empty());
}

int main()
{
    round_trip();
    framing();
    type_checks();
}
