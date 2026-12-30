"""The fixed Centauri wall projection must not conceal missing or changed paths."""

import io
import unittest
from contextlib import redirect_stderr
from importlib import import_module

check = import_module("engines.elegoo-slicer.factory.check")


def plate(tools):
    body = ["; EXECUTABLE_BLOCK_START"]
    traces = [[] for _ in range(tools)]
    for index, z in enumerate(("0.2", "0.4", "0.6", "0.8", "1")):
        body.append(";Z:" + z)
        # Alternate logical tool order on successive layers, as on Carbon 2.
        for tool in sorted(range(tools), reverse=bool(index % 2)):
            body.extend([f"T{tool}", ";TYPE:Prime tower", "G1 X30 Y170 E1"])
            traces[tool].append(f"T{tool} Z{z}")
            roles = ["Outer wall"] if index == 4 else ["Inner wall", "Outer wall"]
            for role in roles:
                moves = [f"G1 X{tool} Y{y} E.1" for y in range(4)]
                body.extend([";TYPE:" + role, "G1 F2599", *moves, "G1 E-.728"])
                traces[tool].extend([role, *moves])
            body.extend([";WIPE_START", "G1 X9 Y1 E-.1", ";WIPE_END"])
    body.append("; EXECUTABLE_BLOCK_END")
    source = "".join("\n".join(t) + "\n" for t in traces)
    return ("\n".join(body) + "\n").encode(), source


class WallComparison(unittest.TestCase):
    def test_tool_order_is_separate_from_exact_wall_order_and_extrusion(self):
        for target, count in (("ECC", 1), ("ECC2", 2)):
            data, source = plate(count)
            with redirect_stderr(io.StringIO()) as stream:
                check.compare_walls(target, "cool", source, data)
            self.assertIn(f"NO-GO: {count * 36} identical", stream.getvalue())
            for changed in (
                source.replace("E.1", "E.10", 1),
                source.replace("X0", "X1", 1),
                source.replace("Y2", "Y3", 1),
                source.replace("T0", "T1", 1),
                source.replace("Z0.4", "Z0.6", 1),
                source.replace("Outer", "Inner", 1),
                source.rstrip(),
                "",
            ):
                with self.assertRaises(ValueError):
                    check.compare_walls(target, "cool", changed, data)

    def test_release_must_contain_every_complete_square_on_each_tool(self):
        data, _ = plate(2)
        for old, new in (
            (b"T1", b"T0"),
            (b";Z:0.2", b";Z:0.4"),
            (b"Inner wall", b"Outer wall"),
            (b"G1 X0 Y1 E.1\n", b""),
            (b"G1 X0 Y1 E.1", b"G2 X0 Y1 E.1"),
            (b"; EXECUTABLE_BLOCK_END", b""),
        ):
            with self.subTest(old=old), self.assertRaises(ValueError):
                check.release_walls("ECC2", data.replace(old, new, 1))
        with self.assertRaises(ValueError):
            check.release_walls("ECC2", plate(1)[0])
