#include "families/slic3r/bounded_output.hpp"

#include <limits>
#include <stdexcept>

namespace {
using namespace prism3d::slic3r;

void require(bool ok, const char *message)
{
    if (!ok)
        throw std::runtime_error(message);
}

std::optional<OutputError> allow() { return std::nullopt; }

void exact_limit_and_binary_bytes()
{
    const auto result = export_bounded(5, allow, [](auto write) {
        return write("G1", 2) && write("\0\xff\n", 3) && write(nullptr, 0);
    });
    require(std::get<std::string>(result) == std::string("G1\0\xff\n", 5), "binary output changed");
}

void refuse_during_write(std::size_t limit, std::size_t prefix, std::size_t count)
{
    const auto result = export_bounded(limit, allow, [&](auto write) {
        require(write("G1 ", prefix), "prefix refused");
        require(!write("X1\n", count), "oversize chunk accepted");
        require(!write("", 0), "writer reopened after refusal");
        require(!write("X", 1), "smaller write accepted after refusal");
        return true; // Faulty exporter reports success anyway.
    });
    require(std::get<OutputError>(result) == OutputError::limit_exceeded, "limit failure lost");
}

void interruption_and_retry(OutputError reason)
{
    std::optional<OutputError> stop = reason;
    const auto check = [&] { return stop; };
    auto result = export_bounded(4, check, [](auto) -> bool {
        throw std::runtime_error("started a refused export");
    });
    require(std::get<OutputError>(result) == reason, "wrong initial refusal");

    stop.reset();
    result = export_bounded(4, check, [&](auto write) {
        require(write("G1", 2), "prefix refused");
        stop = reason;
        require(!write(" X", 2), "write after interruption");
        stop.reset();
        return true;
    });
    require(std::get<OutputError>(result) == reason, "interruption not sticky");

    result = export_bounded(4, check, [&](auto write) {
        require(write("G1 X", 4), "last write refused");
        stop = reason;
        return true;
    });
    require(std::get<OutputError>(result) == reason, "interrupted output committed");

    stop.reset();
    result = export_bounded(4, check, [](auto write) { return write("G0", 2); });
    require(std::get<std::string>(result) == "G0", "retry retained partial bytes");
}

void exporter_failure()
{
    const auto empty = export_bounded(0, allow, [](auto write) { return write(nullptr, 0); });
    require(std::get<OutputError>(empty) == OutputError::empty_output, "empty output committed");

    const auto invalid = export_bounded(2, allow, [](auto write) {
        require(!write(nullptr, 1), "null data accepted");
        return true;
    });
    require(std::get<OutputError>(invalid) == OutputError::export_failed, "invalid write lost");

    const auto failed = export_bounded(2, allow, [](auto write) {
        require(write("G1", 2), "prefix refused");
        return false; // e.g. close failed
    });
    require(std::get<OutputError>(failed) == OutputError::export_failed, "failed output committed");
}

void retry_after_unwind()
{
    const std::string block(4096, 'A');
    try {
        const auto result = export_bounded(block.size(), allow, [&](auto write) -> bool {
            require(write(block.data(), block.size()), "block refused");
            throw std::bad_alloc{};
        });
        (void)result;
        throw std::runtime_error("exporter exception swallowed");
    } catch (const std::bad_alloc &) {
        const auto retry = export_bounded(block.size(), allow, [&](auto write) {
            return write(block.data(), block.size());
        });
        require(std::get<std::string>(retry) == block, "retry after exception failed");
    }
}
} // namespace

int main()
{
    exact_limit_and_binary_bytes();
    refuse_during_write(0, 0, 1);
    refuse_during_write(2, 0, 3);
    refuse_during_write(5, 3, 3);
    refuse_during_write(3, 3, 1);
    refuse_during_write(3, 1, std::numeric_limits<std::size_t>::max());
    exporter_failure();
    interruption_and_retry(OutputError::cancelled);
    interruption_and_retry(OutputError::access_denied);
    retry_after_unwind();
}
