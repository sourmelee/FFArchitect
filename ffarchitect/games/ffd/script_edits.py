"""A project's changes to the command list of an event: other commands, more of them, fewer, in another order.

As long as every command still has its place and size, a change is an ordinary command edit and written in
place. Otherwise the project keeps the whole list of the event (``scripts`` of a map edit); the map gets another
size, so such a project is for FFSeraph (``Project.structural_changes``).

Every stored command is one that FFArchitect offers (``command_palette``), or comes from a command of the game's
files (its origin, ``map:event:block``) and differs only in operands that FFArchitect can edit. A command that was
replaced in place keeps the origin, so that Undo can bring the old one back.
"""
from __future__ import annotations

import re

from .command_palette import is_offered, is_replacement, without_destinations
from .event_commands import is_operand_change, validate_block_targets
from .event_ir import decode_event_map
from .event_references import event_call, local_branch_references
from .event_script import MAX_COMMANDS, Command, Script

OPERATION = "event_scripts"
COMMON_EVENTS = 10000                  # the map ID of a chapter's common events
START = 5                              # operand offset of a call's starting block
MAX_STEPS = 32                         # the longest route of the game's own Move actor commands


class ScriptEdits:
    """Mixin of :class:`~ffarchitect.games.ffd.project.Project`."""

    def event_script(self, m, event_index: int) -> list[Command]:
        """The commands of an event with the project's changes."""
        edit = self._checked_edit(m)
        stored = edit["scripts"].get(str(event_index))
        if stored is not None:
            return commands_from_json(stored)
        from .project import command_offsets
        found, origins = [], self._origins(m, event_index)
        for block, (pos, length) in enumerate(command_offsets(m.raw, event_index)):
            changed = edit["commands"].get(f"{event_index}:{block}")
            found.append(Command(m.raw[pos:pos + length] if changed is None else bytes.fromhex(changed), origins[block]))
        return found

    def script_calls(self, m, event_index: int) -> tuple[dict, list[str]]:
        """Calls on the map that start this event at a certain command: ({(event, block): command}, remarks on
        calls that read the command from a variable)."""
        events = decode_event_map(self.effective_events(m)).events
        ident = int.from_bytes(events[event_index].header[:2], "big")
        found, unknown = {}, []
        for index, event in enumerate(events):
            for block, packet in enumerate(event.packets):
                call = event_call(packet.data)
                if call is None or index == event_index and not call.start_block.indirect:
                    continue                  # a call from the event itself is one of its own destinations
                if call.start_block.indirect and (call.event.indirect or call.event.value == ident):
                    who = int.from_bytes(event.header[:2], "big")
                    unknown.append(f"Event {who}, block {block}, calls "
                                   + ("an event" if call.event.indirect else "this event")
                                   + " at a block that it reads from a variable.")
                elif not call.event.indirect and call.event.value == ident and call.start_block.value > 0:
                    found[index, block] = call.start_block.value
        return found, unknown

    def open_script(self, m, event_index: int) -> Script:
        """The event's commands, ready to change; give the result to :meth:`set_script`."""
        events = decode_event_map(self.effective_events(m)).events
        return Script(self.event_script(m, event_index), self.script_calls(m, event_index)[0].items(),
                      int.from_bytes(events[event_index].header[:2], "big"))

    def set_script(self, key: str, event_index: int, script, *, expected_hash=None, expected=None) -> None:
        """Take over a changed :class:`Script` (or a plain list of commands), and the calls that start inside it."""
        self._require_writable(OPERATION)
        from .project import digest
        m = self.map(key)
        if expected_hash is not None and digest(m.raw) != expected_hash:
            raise ValueError("Source map changed since it was opened; select it again")
        if expected is not None and self.event_script(m, event_index) != list(expected):
            raise ValueError("The event changed since it was opened")
        commands = script.commands() if isinstance(script, Script) else list(script)
        calls = script.calls() if isinstance(script, Script) else {}
        self._check_script(m, commands)
        if m.ref.map_id == COMMON_EVENTS:
            self._refuse_outside_calls(m, event_index)
        before = self.edits.get(key)
        edit = self._checked_edit(m)
        plain = self._as_command_edits(m, event_index, commands)
        kept = {address: packet for address, packet in edit["commands"].items() if address.split(":")[0] != str(event_index)}
        scripts = {event: stored for event, stored in edit["scripts"].items() if event != str(event_index)}
        if plain is None:
            scripts[str(event_index)] = commands_to_json(commands)
        self._store_edit(key, {**edit, "commands": {**kept, **(plain or {})}, "scripts": scripts})
        try:
            now = self.script_calls(m, event_index)[0] if calls else {}
            for (event, block), start in calls.items():
                if now.get((event, block), 0) != start:
                    packet = bytearray(self.event_script(m, event)[block].packet)
                    packet[START:START + 2] = start.to_bytes(2, "big", signed=True)
                    self.set_commands(key, event, ((block, bytes(packet), None),))
            decode_event_map(self.effective_events(m))
        except (ValueError, IndexError, OverflowError):
            self.edits.pop(key, None)
            if before is not None:
                self.edits[key] = before
            raise

    def _check_script(self, m, commands) -> None:
        if len(commands) > MAX_COMMANDS:
            raise ValueError("An event cannot have more commands")
        maps = {self.file_map(m): m}
        for block, command in enumerate(commands):
            self.check_command(command, maps)
            for ref in local_branch_references(command.packet):
                if not 0 <= ref.destination_block <= len(commands):
                    raise ValueError(f"Block {block} leads to block {ref.destination_block}, which does not exist")
            validate_block_targets(None, command.packet, block, len(commands))

    def check_command(self, command: Command, maps=None) -> None:
        """ValueError unless the command is one of the game's own, with permitted changes, or an offered one."""
        if not isinstance(command.packet, bytes) or len(command.packet) > 255:
            raise ValueError("Invalid command")
        base = None if command.origin is None else self.origin_packet(command.origin, maps)
        if is_offered(command.packet):
            return
        if base is None:
            raise ValueError("This command is neither from the game's files nor one that FFArchitect offers")
        plain, base = without_destinations(command.packet), without_destinations(base)
        if plain[:1] == base[:1] == b"\x68" and 6 <= len(plain) <= 5 + MAX_STEPS:
            base = with_steps(base, len(plain) - 5)
        if plain != base and not is_operand_change(base, plain):
            raise ValueError("Unsupported command or protected command bytes")

    def origin_packet(self, origin: str, maps=None) -> bytes:
        """The command of the source files at ``map:event:block``."""
        from .project import command_offsets
        match = re.fullmatch(r"(\d+:\d+:\d+):(\d+):(\d+)", origin) if isinstance(origin, str) else None
        if match is None or match[1] not in self.source_maps:
            raise ValueError(f"There is no command {origin} in the source files")
        maps = {} if maps is None else maps
        if match[1] not in maps:
            maps[match[1]] = self.map(match[1])
        raw = maps[match[1]].source
        places = command_offsets(raw, int(match[2]))
        if int(match[3]) >= len(places):
            raise ValueError(f"There is no command {origin} in the source files")
        pos, length = places[int(match[3])]
        return raw[pos:pos + length]

    @staticmethod
    def _as_command_edits(m, event_index, commands) -> dict | None:
        """The list as edits in place, or None when a command has another place or size."""
        from .project import command_offsets
        places = command_offsets(m.raw, event_index)
        if [length for _pos, length in places] != [len(command.packet) for command in commands]:
            return None
        found = {}
        for block, ((pos, length), command) in enumerate(zip(places, commands)):
            original = m.raw[pos:pos + length]
            if command.packet == original:
                continue
            if not is_operand_change(original, command.packet) and not is_replacement(original, command.packet):
                return None
            found[f"{event_index}:{block}"] = command.packet.hex()
        return found

    def _refuse_outside_calls(self, m, event_index) -> None:
        """Common events are called from every map of the chapter. The game's own maps always call them at the
        start; only a changed map can start one in the middle."""
        from .project import event_offsets
        ident = int.from_bytes(m.raw[event_offsets(m.raw)[event_index]:][:2], "big")
        for key in self.edits:
            if key == m.ref.key or self.maps[key].group != m.ref.group:
                continue
            for event in decode_event_map(self.effective_events(self.map(key))).events:
                for packet in event.packets:
                    call = event_call(packet.data)
                    if (call is not None and not call.event.indirect and call.event.value == ident
                            and not call.start_block.indirect and call.start_block.value > 0):
                        raise ValueError(f"Map {key} calls this common event at block {call.start_block.value}; "
                                         "let that call start at block 0 first")

    def _set_script_commands(self, key, m, event_index, changes, replace) -> list:
        """``set_commands`` for an event whose whole list is stored."""
        commands, applied, seen = self.event_script(m, event_index), [], set()
        for block, packet, expected_current in changes:
            if type(block) is not int or not 0 <= block < len(commands):
                raise ValueError("Command block index is outside the event")
            if block in seen:
                raise ValueError("Duplicate command block in batch")
            seen.add(block)
            current = commands[block]
            if expected_current is not None and current.packet != expected_current:
                raise ValueError("Command changed since it was opened")
            if packet == current.packet:
                continue
            changed = Command(packet, current.origin)
            self.check_command(changed)
            if len(packet) != len(current.packet) or not replace and not is_operand_change(current.packet, packet):
                raise ValueError("Unsupported command or protected command bytes")
            applied.append((block, current.packet, packet))
            commands[block] = changed
        if applied:
            self.set_script(key, event_index, commands)
        return applied

    def load_scripts(self, key: str, stored, version: int) -> None:
        if not isinstance(stored, dict) or version < 13 and stored:
            raise ValueError(f"Invalid command lists for {key}")
        for event, commands in stored.items():
            if not isinstance(event, str) or not re.fullmatch(r"\d+", event):
                raise ValueError(f"Invalid event index {event}")
            self.set_script(key, int(event), commands_from_json(commands))


def with_steps(packet: bytes, count: int) -> bytes:
    """A Move actor command with ``count`` steps: cut off at the end, or filled up with pauses."""
    if len(packet) != 5 + packet[4]:
        raise ValueError("Unsupported command or protected command bytes")
    return packet[:4] + bytes([count]) + packet[5:].ljust(count, b"\x0b")[:count]


def commands_to_json(commands) -> list:
    return [[command.packet.hex(), command.origin] for command in commands]


def commands_from_json(stored) -> list[Command]:
    if (not isinstance(stored, list) or any(
            not isinstance(item, list) or len(item) != 2 or not isinstance(item[0], str)
            or not re.fullmatch(r"(?:[0-9a-f]{2})*", item[0]) or not isinstance(item[1], (str, type(None))) for item in stored)):
        raise ValueError("Invalid command list in the project")
    return [Command(bytes.fromhex(packet), origin) for packet, origin in stored]
