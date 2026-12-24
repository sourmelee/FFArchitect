"""Conservative semantic diagnostics for known event-command hazards."""
from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    message: str
    evidence: str


def command_findings(packet: bytes) -> tuple[Finding, ...]:
    if not packet:
        return ()
    op = packet[0]
    evidence = "FFOracle docs/formats/events.md, Fade, flash and shake"
    if op == 0x2a and len(packet) == 10 and int.from_bytes(packet[7:9], "big", signed=True) <= 0:
        return (Finding("event.fade.nonpositive_duration", "warning",
                        "A nonpositive screen-fade duration does not finish normally; waiting can stall the event.",
                        evidence),)
    if op == 0x2b and len(packet) == 5 and int.from_bytes(packet[4:5], "big", signed=True) <= 0:
        return (Finding("event.flash.nonpositive_duration", "warning",
                        "A nonpositive flash duration does not generate its completion trigger; the event can stall.",
                        evidence),)
    if op == 0x67 and len(packet) == 5:
        from .event_commands import VARIABLE_COUNTS

        findings = []
        if packet[4] == 0:
            findings.append(Finding("event.key_wait.empty_mask", "warning",
                                    "No button can satisfy this wait; the event can stall.",
                                    "FFOracle ffd/field/scheduler.py, Scheduler.move_wait"))
        bank, index = packet[1], int.from_bytes(packet[2:4], "big")
        evidence = "FFOracle ffd/field/scheduler.py, Scheduler.move_wait; ffd/field/vm_vars.py, set_variable"
        if bank < len(VARIABLE_COUNTS) and index >= VARIABLE_COUNTS[bank]:
            findings.append(Finding("event.key_wait.variable_outside_bank", "warning",
                                    f"Destination variable {bank}:{index} is outside its nominal bank; "
                                    "the original does not bounds-check the write and may alter other field state.",
                                    evidence))
        elif (bank == 5 and index not in (0, 2, 3, 5, 6, 7)) or bank > 5:
            findings.append(Finding("event.key_wait.variable_not_writable", "warning",
                                    f"Destination variable {bank}:{index} is not writable by the reference model; "
                                    "the button result is not stored.",
                                    evidence))
        return tuple(findings)
    if op == 0x66:
        from .event_references import event_call

        call = event_call(packet)
        if call is None:
            return ()
        evidence = "FFOracle ffd/field/flow_ops.py, run_flow_op and _bank2; ffd/field/vm_vars.py, VAR_BASE"
        findings = []
        for kind, operand in (("event", call.event), ("block", call.start_block)):
            if operand.indirect and not 0 <= operand.value < 32:
                findings.append(Finding(
                    f"event.call.{kind}_variable_outside_bank", "warning",
                    f"Indirect call {kind} operand uses bank-2 variable {operand.value}, outside its nominal "
                    "0–31 range; the original does not bounds-check the read and may access unrelated field state.",
                    evidence))
        return tuple(findings)
    if (op == 0x03 and len(packet) == 17 and packet[1] in (9, 10)
            and not packet[2] & 0x24 and int.from_bytes(packet[7:9], "big", signed=True) in (4, 5)
            and int.from_bytes(packet[13:17], "big", signed=True) == 0):
        return (Finding("event.variable.zero_divisor", "warning",
                        "Division or remainder by zero returns zero in the reference model instead of performing arithmetic.",
                        "FFOracle ffd/field/vm_vars.py, calculate and get_reference"),)
    return ()


def introduced_command_findings(before: bytes, after: bytes) -> tuple[Finding, ...]:
    existing = {finding.code for finding in command_findings(before)}
    findings = [finding for finding in command_findings(after) if finding.code not in existing]
    if (before != after and len(before) >= 5 and len(after) == len(before)
            and before[0] == after[0] == 0x68 and before[5:] != after[5:]
            and any(value in (0x30, 0x32) for value in after[5:])):
        findings.append(Finding(
            "event.route.jump_lookahead", "warning",
            "Changing a route containing a jump can alter its destination or timing.",
            "FFSeraph src/field_motor.cpp, fieldJumpDestination",
        ))
    return tuple(findings)


def appearance_findings(header: bytes) -> tuple[Finding, ...]:
    evidence = "FFSeraph src/field_runtime.cpp, fieldEventAppears; FFOracle ffd/field/scheduler.py, check_appear"
    findings = []
    if header[28]:
        findings.append(Finding("ffseraph.appearance.item", "warning",
                                "FFSeraph's inspected implementation does not support item appearance conditions.",
                                evidence))
    if header[34]:
        findings.append(Finding("ffseraph.appearance.timer", "warning",
                                "FFSeraph's inspected implementation does not support timer appearance conditions.",
                                evidence))
    if header[31] and int.from_bytes(header[32:34], "big", signed=True) == 0:
        findings.append(Finding("ffseraph.appearance.member_zero", "warning",
                                "FFSeraph omits an original character-0 appearance matching case.", evidence))
    return tuple(findings)


def _map_findings(project, keys) -> list[dict]:
    from .event_ir import decode_event_map
    from .project import event_offsets

    findings = []
    for key in sorted(keys):
        try:
            m = project.map(key)
            effective = decode_event_map(project.effective_events(m)).events
            offsets, sources = event_offsets(m.raw), {key: m}
        except (OSError, ValueError, KeyError, IndexError) as exc:
            raise ValueError(f"Cannot inspect map {key}: {exc}") from exc
        for event_index, event_pos in enumerate(offsets):
            event_id = int.from_bytes(m.raw[event_pos:event_pos + 2], "big")
            original_appearance = {f.code for f in appearance_findings(m.raw[event_pos:event_pos + 63])}
            for issue in appearance_findings(effective[event_index].header):
                findings.append({**asdict(issue), "map": key, "event_index": event_index,
                                 "event_id": event_id, "block_index": None,
                                 "origin": "preexisting" if issue.code in original_appearance else "introduced"})
            for block_index, command in enumerate(project.event_script(m, event_index)):
                packet = command.packet
                original = project.origin_packet(command.origin, sources) if command.origin is not None else b""
                introduced = {f.code for f in introduced_command_findings(original, packet)}
                issues = list(command_findings(packet))
                issues.extend(f for f in introduced_command_findings(original, packet)
                              if f.code not in {issue.code for issue in issues})
                for issue in issues:
                    findings.append({**asdict(issue), "map": key, "event_index": event_index,
                                     "event_id": event_id,
                                     "block_index": block_index,
                                     "origin": "introduced" if issue.code in introduced else "preexisting"})
    return findings


def edited_map_findings(project) -> list[dict]:
    """Inspect known hazards in edited maps, without inferring dynamic references."""
    return _map_findings(project, project.edits)


def all_map_findings(project) -> list[dict]:
    """Inspect known hazards in every indexed map, including unedited maps."""
    return _map_findings(project, project.maps)


def map_findings(project, key: str) -> list[dict]:
    """Inspect one indexed map, including applied edits."""
    return _map_findings(project, (key,))


# Commands that can leave a loop or hand control back to the scheduler: waits,
# dialogs and menus, calls, the end, conditions, battle and map transfer
# (FFOracle docs/formats/events.md "Event scheduler", "Flow, wait and audio ops").
LOOP_EXITS = frozenset({0x00, 0x01, 0x2a, 0x2b, 0x2c, 0x32, 0x34, 0x3b, 0x3c, 0x3d, 0x41, 0x50,
                        0x55, 0x57, 0x66, 0x67, 0x69, 0x6c, 0xaa})


def branch_findings(packets, index: int, packet: bytes) -> tuple[Finding, ...]:
    """Warnings for the local branches of ``packet`` placed at ``index`` in ``packets``."""
    from .event_references import local_branch_references

    evidence = "FFOracle docs/formats/events.md, Event scheduler (a script runs until it waits)"
    findings = []
    for ref in local_branch_references(packet) if packet and packet[0] in (0x3f, 0x40) else ():
        target = ref.destination_block
        if target == index:
            findings.append(Finding("event.branch.self", "warning",
                                    f"The {ref.kind} returns to its own block; it repeats without waiting "
                                    "whenever it is taken.", evidence))
        elif 0 <= target < index:
            body = list(packets[target:index])
            if not any(p and p[0] in LOOP_EXITS for p in body):
                findings.append(Finding("event.branch.loop_without_exit", "warning",
                                        f"The {ref.kind} loops back to block {target}, and no command in "
                                        f"blocks {target}–{index - 1} is known to wait, call, end or branch: "
                                        "the field can freeze.", evidence))
    return tuple(findings)


def introduced_branch_findings(packets, index: int, before: bytes, after: bytes) -> tuple[Finding, ...]:
    existing = {finding.message for finding in branch_findings(packets, index, before)}
    return tuple(f for f in branch_findings(packets, index, after) if f.message not in existing)


# Commands whose actor GetCharaOfEventID returns unchecked (null dereference when absent).
UNCHECKED_ACTOR_OPS = {0x20: ("Actor event ID",), 0x5a: ("Actor event ID", "Source actor event ID")}


def actor_findings(before: bytes, after: bytes, actors) -> tuple[Finding, ...]:
    """Warn when a changed direct actor is not a character event of this map.

    ``actors``: character event IDs of the map; the player (field_constant.dat byte 0x0b,
    125; FFOracle field_constant.md) always exists and is added.
    The original does not check these actors; a missing one crashes the game.
    Common events run on whichever map is loaded, so an empty set skips the check.
    """
    from .command_palette import PLAYER_EVENT_ID
    from .event_commands import command_fields

    names = UNCHECKED_ACTOR_OPS.get(after[0] if after else -1, ())
    if not actors or not names:
        return ()
    known = set(actors) | {PLAYER_EVENT_ID}
    findings = []
    for field in command_fields(after):
        if field.name in names and field.read(after) != field.read(before) and field.read(after) not in known:
            findings.append(Finding(
                "event.actor.unchecked", "warning",
                f"{field.name} {field.read(after)} is not a character event on this map. The original "
                "does not check it: if no actor has this ID when the command runs, the game crashes.",
                "libjniproxy.so MoveScript cases 0x20/0x5a (GetCharaOfEventID result not null-checked)"))
    return tuple(findings)


COMMON_EVENT_MAP = 10000          # the common-event pool (FFOracle events.md)


def rectangle_findings(before: bytes, after: bytes, width: int, height: int) -> tuple[Finding, ...]:
    """Fill map rectangle (0x2f): the original does not clip the rectangle to the map."""
    from .event_commands import command_fields

    if not after or after[0] != 0x2f or len(after) != 13:
        return ()
    values = {f.name: f.read(after) for f in command_fields(after)}
    if values == {f.name: f.read(before) for f in command_fields(before)}:
        return ()
    needed = ("Width", "Height", "X coordinate", "Y coordinate")
    if not all(name in values for name in needed):
        return ()                      # a variable position is only known at runtime
    if (values["X coordinate"] + values["Width"] <= width
            and values["Y coordinate"] + values["Height"] <= height):
        return ()
    return (Finding("event.fill_rect.outside_map", "warning",
                    f"The rectangle reaches past this map ({width}×{height}). The original does not clip "
                    "it and writes outside the layer, corrupting other map data.",
                    "libjniproxy.so MoveScript case 0x2f (no bounds check)"),)
