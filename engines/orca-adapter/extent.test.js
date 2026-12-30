import { expect, test } from "bun:test";
import { bind } from "./extent";
import { bind as sections } from "./sections";

const MiB = 1024 ** 2;
const file = name => ({ name, usedBytes: 0, contents: new Uint8Array() });
const job = { plate: { objects: [], materials: [] }, settings: { process: { layer_height: 0.2 } }, maxOutputBytes: 8 };

// Stand in for the pinned MEMFS write paths. Use the actual port and
// boundScratch, including the cached write and direct (msync) write.
function fixture(limit, execute, binding = bind) {
  const memfs = {
    expandFileStorage(node, end) {
      if (node.contents.length >= end) return;
      const bytes = new Uint8Array(Math.max(end, node.contents.length * 2));
      bytes.set(node.contents);
      node.contents = bytes;
    },
    resizeFileStorage(node, size) {
      const bytes = new Uint8Array(size);
      bytes.set(node.contents.subarray(0, Math.min(size, node.usedBytes)));
      node.contents = bytes;
      node.usedBytes = size;
    },
    stream_ops: {
      write({ node }, bytes, offset, size, position, canOwn) {
        if (canOwn) throw Error("Borrowed write");
        if (!node.usedBytes && !position) node.contents = bytes.slice(offset, offset + size);
        else {
          memfs.expandFileStorage(node, position + size);
          node.contents.set(bytes.subarray(offset, offset + size), position);
        }
        node.usedBytes = Math.max(node.usedBytes, position + size);
        return size;
      },
    },
  };
  const stream = { ...memfs.stream_ops };
  memfs.ops_table = { file: { stream } };
  const FS = { filesystems: { MEMFS: memfs }, ErrnoError: Error, streams: [null] };
  const engine = {
    FS, HEAPU8: Uint8Array.of(0, 7, 8, 9), _gcode: () => 1, _grams: () => 1, _seconds: () => 1, _no_space: () => 51,
    _execute: () => execute(stream.write, memfs, FS),
  };
  const { run, scratch } = binding(engine, 0, limit);
  return { run: () => run(job, () => {}), scratch };
}

test("the section diagnostic adds only private counters to extent results", () => {
  const withCounters = (engine, ...args) => sections({
    ...engine, _section_calls: () => 18, _section_checks: () => 4, _section_hits: () => 10,
  }, ...args);
  for (const size of [3, -2]) {
    const baseline = fixture(MiB, () => size);
    const candidate = fixture(MiB, () => size, withCounters);
    expect(candidate.run()).toEqual(baseline.run());
    expect(candidate.scratch).toEqual({
      ...baseline.scratch, sections: { calls: 18, checks: 4, hits: 10 },
    });
  }
});

test("both large passes grow in place, then retire before the SDK snapshots the independent output", () => {
  const passes = [file("plate_1.gcode.tmp"), file("plate_1.gcode.tmp.postprocess")];
  const total = 2 * (MiB + 5);
  const { run, scratch } = fixture(total, (write, memfs) => {
    for (const node of passes) {
      const data = Uint8Array.of(42);
      write({ node }, data, 0, 1, 0);
      // Small-file doubling can leave spare capacity across 1 MiB.
      write({ node }, data, 0, 1, 600_000);
      write({ node }, data, 0, 1, 700_000);
      write({ node }, data, 0, 1, MiB - 1);
      const store = node.contents.buffer;
      expect(store.byteLength).toBe(MiB);
      expect(store.maxByteLength).toBe(total);
      memfs.stream_ops.write({ node }, data, 0, 1, MiB + 4, true);
      data[0] = 13;
      write({ node }, data, 0, 1, MiB); // overwrite, no shrink or charge
      expect(node.contents.buffer).toBe(store);
      expect(node.contents[0]).toBe(42);
      expect(node.contents[700_000]).toBe(42);
      expect([...node.contents.slice(-6)]).toEqual([42, 13, 0, 0, 0, 42]);
    }
    passes[1].name = "plate_1.gcode"; // postprocess renamed over the first pass
    return 3;
  });
  expect([...run().bytes]).toEqual([7, 8, 9]);
  expect(passes.map(node => node.contents.length)).toEqual([0, 0]);
  expect(scratch).toEqual({
    firstPassBytes: MiB + 5, postBytes: MiB + 5, scratchBytes: total, refusedGrowth: 0, releasedBytes: total,
  });
});

test("one byte short refuses before resizing, even after truncate and rename; exact retry works", () => {
  for (const short of [1, 0]) {
    const { run, scratch } = fixture(MiB + 4 - short, (write, memfs) => {
      const node = file("plate_1.gcode.tmp"), data = Uint8Array.of(1);
      write({ node }, data, 0, 1, MiB - 1);
      const other = file("settings");
      memfs.resizeFileStorage(other, 2);
      memfs.resizeFileStorage(other, 0);
      other.name = "renamed";
      write({ node: other }, data, 0, 1, 0);
      const append = () => write({ node }, data, 0, 1, MiB);
      if (short) {
        expect(append).toThrow("51");
        expect(node.contents.length).toBe(MiB);
        expect(() => write({ node }, data, 0, 1, 0)).toThrow("51");
      } else append();
      return 3; // Even a falsely successful native result cannot bypass ENOSPC.
    });
    const result = run();
    if (short) expect(result).toEqual({ failure: "limit" });
    else expect([...result.bytes]).toEqual([7, 8, 9]);
    expect(scratch.scratchBytes).toBe(MiB + 4 - short);
    expect(scratch.refusedGrowth).toBe(short);
  }
});

test("do not shrink an open unlinked export, or claim a large pass that skipped expansion", () => {
  const node = file("plate_1.gcode.tmp");
  const open = fixture(MiB, (write, _memfs, fs) => {
    write({ node }, Uint8Array.of(42), 0, 1, MiB - 1);
    fs.streams.push({ node });
    return 3;
  });
  expect(open.run).toThrow("Export scratch still open");
  expect(node.contents[MiB - 1]).toBe(42);
  const skipped = fixture(MiB, write => {
    write({ node: file("plate.gcode.tmp") }, new Uint8Array(MiB), 0, MiB, 0);
    return 3;
  });
  expect(skipped.run()).toEqual({ failure: "native" });
});

test("at most two export reservations; unrelated scratch keeps normal storage", () => {
  const { run } = fixture(4 * MiB, write => {
    const append = node => write({ node }, Uint8Array.of(1), 0, 1, MiB - 1);
    const mesh = file("mesh.stl");
    append(mesh);
    expect(mesh.contents.buffer.resizable).toBe(false);
    append(file("plate.gcode.tmp"));
    append(file("plate.gcode.tmp.postprocess"));
    append(file("another.gcode.tmp"));
    return 3;
  });
  expect(run).toThrow("Unexpected additional export scratch");
});
