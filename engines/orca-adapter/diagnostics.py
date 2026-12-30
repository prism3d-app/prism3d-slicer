"""Observe the SDK warning, not a release receipt or a user recommendation."""

from decimal import Decimal

from tools.ci import compare_orca_u1 as u1
from tools.ci.orca_cli.candidate import report
from tools.ci.orca_cli.support.report import deposits
from tools.ci.orca_cli.tower.report import bed_trigger

# Pinned Muon processor_warning_text plus session.patch's ordered slot suffixes.
BED_TEXT = (
    "The current heatbed temperature is relatively high. The nozzle may clog when "
    "printing this filament in a closed environment. Please open the front door "
    "and/or remove the upper glass."
)


def u1_trigger(row):
    # Same one-to-one slot mapping as the ledge test. The pair has extra
    # extrusion resets and the fine box has more layers than the standard box.
    lines = report.normalized(row["gcode"])
    plan = u1.Plan([], [], [], u1.effective_config(lines))
    u1.read_commands(plan, lines)
    feed = Decimal(0)
    for layer in plan.layers:
        feed = layer.read_moves(feed)
    temperatures = report.summary(lines, plan)["temperatures"]
    return bed_trigger(row["evidence"]["settings"], temperatures, deposits(plan))


def check_delivery(row, slots):
    actual = [event for event in row["events"] if event["op"] == "warning"]
    expected = []
    if slots:
        expected.append(
            {
                "op": "warning",
                "code": "orca.1000C001",
                "message": BED_TEXT + "".join(f" [{slot}]" for slot in slots),
            }
        )
    if actual != expected:
        raise ValueError("unexpected SDK warning text, code or filament slots")
    return actual


def compare(name, first, repeat):
    # summarize() has already checked both output pins and identical settings.
    # Do not project U1's command grammar or threshold assumptions onto A250.
    trigger = None if name == "second" else u1_trigger(first)
    slots = [] if trigger is None else trigger["affectedSlots"]
    if name != "second" and slots != (["0", "1"] if name == "pair" else ["0"]):
        raise ValueError("unexplained U1 processor warning")
    warnings = check_delivery(first, slots)
    check_delivery(repeat, slots)
    return {"warnings": warnings, "bedTrigger": trigger}
