type FileSystem = {
  stat(path: string): { mode: number; size: number };
  isFile(mode: number): boolean;
  readFile(path: string): Uint8Array<ArrayBuffer>;
  writeFile(path: string, bytes: Uint8Array): void;
  unlink(path: string): void;
};

export type SliceFactory = (options: {
  noInitialRun: boolean;
  print(line: string): void;
  printErr(line: string): void;
  onExit(code: number): void;
  onAbort(reason: unknown): void;
}) => Promise<{ FS: FileSystem; callMain(args: string[]): void }>;

export function runSlice(create: SliceFactory, sdkMesh?: Uint8Array): Promise<{
  archive: Uint8Array<ArrayBuffer>;
  gcode: Uint8Array<ArrayBuffer>;
  logs: string[];
}>;
