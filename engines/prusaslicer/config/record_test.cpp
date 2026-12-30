#include "record.hpp"

#include <cassert>

using prism3d::prusa::config_trace::Record;

template<class Error, class Action>
void rejects(Action action)
{
    try {
        action();
        assert(false);
    } catch (const Error &) {}
}

struct Relative {
    double value;
    bool percent;
};

struct Nullable {
    size_t size() const { return 3; }
    bool nullable() const { return true; }
    bool is_nil(size_t i) const { return i == 1; }
};

void keys_and_strings()
{
    Record a, b;
    const auto emit = [](Record &out, auto keys) {
        out.options(keys, [&](const std::string &key) { out.word(key == "a" ? 1 : 2); });
    };
    emit(a, std::vector<std::string>{"b", "a"});
    emit(b, std::vector<std::string>{"a", "b"});
    assert(a.data() == b.data());
    assert(a.data().size() == 22 && a.data()[8] == 'a' && a.data()[17] == 'b');
    rejects<std::runtime_error>([&] { emit(a, std::vector<std::string>{"a", "a"}); });
    rejects<std::runtime_error>([&] { emit(a, std::vector<std::string>{}); });

    Record strings;
    strings.text(std::string("a\0;\n", 4));
    strings.text("");
    assert(strings.data() == std::string("\4\0\0\0a\0;\n\0\0\0\0", 12));
}

void nullable_percentages()
{
    Record vector;
    const auto nil = std::numeric_limits<double>::quiet_NaN();
    const std::vector<Relative> values{{1., false}, {nil, false}, {1., true}};
    vector.vector(Nullable{}, values, [&](const auto &v) { vector.relative(v); });
    const auto &data = vector.data();
    assert(data.size() == 40);
    assert(data[0] == 3);
    assert(data[4] == 0 && data[16] == 0);   // Present, absolute.
    assert(data[20] == 1);                   // Nil, no payload.
    assert(data[24] == 0 && data[36] == 1);  // Present, percentage.
    assert(data.substr(8, 8) == std::string("\0\0\0\0\0\0\xf0\x3f", 8));
    assert(data.substr(8, 8) == data.substr(28, 8));
    rejects<std::runtime_error>([&] { vector.vector(Nullable{}, std::vector<int>{1}, [](int) {}); });
    Record next;
    next.real(std::nextafter(1., 2.));
    assert(next.data() != data.substr(8, 8));
    rejects<std::runtime_error>([&] { next.real(nil); });
    rejects<std::runtime_error>([&] { next.real(std::numeric_limits<double>::infinity()); });
}

void bounds()
{
    Record full;
    full.text(std::string(Record::limit - 4, 'x'));
    assert(full.data().size() == Record::limit);
    rejects<std::length_error>([&] { full.word(0); });
    rejects<std::length_error>([&] { Record{}.text(std::string(Record::limit - 3, 'x')); });
    rejects<std::length_error>([] { Record{}.count(std::numeric_limits<size_t>::max()); });
}

int main()
{
    keys_and_strings();
    nullable_percentages();
    bounds();
}
