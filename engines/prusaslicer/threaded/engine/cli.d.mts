export function invoke(request: {
  args: string[];
  inputs: Record<string, Uint8Array>;
  output: string;
  maxBytes: number;
}): Promise<{ bytes: Uint8Array<ArrayBuffer>; logs: string[] }>;
