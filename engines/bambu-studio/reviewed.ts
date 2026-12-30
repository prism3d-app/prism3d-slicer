// Diagnostic fields from both reviewed release traces in job 163056315560.
// The exports differ; the route, temperature and residual fields agree.
// No command admission here: evidence.py checks the entire stream.
export type Route = { change: number; nextXYE: number; approachXY: string[][] };
export type Heater = {
  afterXYE: number; filament: number; target: number; phase: "C" | "W"; wait: boolean;
};

function route(change: number, nextXYE: number, ...points: string[]): Route {
  return { change, nextXYE, approachXY: points.map(point => point.split(" ")) };
}

const lower = ["X42.02 Y234.347", "X42.02 Y214.966", "X9.939 Y214.966", "X9.939 Y222.91", "X17.58 Y222.91"];
const tower = [
  route(2, 351, ...lower),
  route(3, 471, "X42.02 Y236.11", "X34.38 Y236.11"),
  route(4, 849, "X42.02 Y222.91", "X34.38 Y222.91"),
  route(5, 977, "X42.02 Y242.922", "X42.02 Y244.454", "X9.939 Y244.454", "X9.939 Y236.11", "X17.58 Y236.11"),
  route(6, 1177, ...lower),
];
const temperatures: Heater[] = [
  { afterXYE: 1, filament: 1, target: 220, phase: "W", wait: false },
  { afterXYE: 350, filament: 0, target: 173, phase: "C", wait: true },
  { afterXYE: 396, filament: 0, target: 210, phase: "W", wait: false },
  { afterXYE: 470, filament: 1, target: 210, phase: "C", wait: true },
  { afterXYE: 823, filament: 1, target: 210, phase: "W", wait: false },
  { afterXYE: 848, filament: 0, target: 212, phase: "C", wait: true },
  { afterXYE: 976, filament: 1, target: 210, phase: "C", wait: true },
  { afterXYE: 976, filament: 0, target: 210, phase: "W", wait: false },
  { afterXYE: 1176, filament: 1, target: 210, phase: "W", wait: false },
  { afterXYE: 1176, filament: 0, target: 0, phase: "C", wait: true },
];

export function reviewed(variant: string) {
  const settings = variant === "factory"
    ? "400e0a5df9b0fda6feff1c0b07e6072d14d24cafd711abbfcb0e43292dbebafb"
    : "d4ef9daf095b40eb13971d37e7aabeaeed79b04c9db67bf3c024939fb1458fd2";
  return {
    settings, tower, temperatures,
    otherSha256: "647c963448044cb8f4b6137b5cab4d303f9a967bc767c7bbac6f9e465db888c0",
  };
}
