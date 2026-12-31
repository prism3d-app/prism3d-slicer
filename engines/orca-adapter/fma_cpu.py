"""Check Linux's usable x86 features inside the uncached execution stage."""

from pathlib import Path


def require_features(cpuinfo):
    processors = cpuinfo.strip().split("\n\n")
    for record in processors:
        fields = {}
        for line in record.splitlines():
            key, _, value = line.partition(":")
            fields[key.strip()] = value.strip()
        if not fields.get("processor", "").isdigit():
            raise ValueError("missing Linux processor record")
        if not {"avx", "fma"} <= set(fields.get("flags", "").split()):
            raise ValueError("AMD64 experiment requires usable AVX and FMA on every processor")


if __name__ == "__main__":
    require_features(Path("/proc/cpuinfo").read_text())
    print("Verified Linux AVX and FMA support")
