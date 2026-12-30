// Private SDK diagnostic; never imported by the default worker.
import { bind as extent, type Native as Extent } from "./extent";

export interface Native extends Extent {
  _section_calls(): number;
  _section_checks(): number;
  _section_hits(): number;
}

export function bind(engine: Native, index: number, scratchLimit: number) {
  const { run, scratch } = extent(engine, index, scratchLimit);
  const sections = { calls: 0, checks: 0, hits: 0 };
  const measured: typeof run = (job, emit) => {
    const result = run(job, emit);
    sections.calls = engine._section_calls();
    sections.checks = engine._section_checks();
    sections.hits = engine._section_hits();
    return result;
  };
  return { run: measured, scratch: Object.assign(scratch, { sections }) };
}
