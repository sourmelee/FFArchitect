# Upstream findings register

[Documentation home](README.md) · [Milestone plan](milestone-plan.md)

Knowledge FFArchitect produced that belongs in FFOracle (format authority)
or FFSeraph (runtime). Each entry is a package the owner approves per case;
FFArchitect does not edit either repository on its own. Status: **proposed**,
**approved**, **applied** (with the upstream commit) or **declined**.

## U1 Start battle packets are 23 bytes (FFOracle) — proposed

- **Finding:** all 15 retail `0x50` packets (1.1.9 and 1.2.0) are 23 bytes:
  opcode, seven (indirect u8, u16BE) operands, plus one trailing byte.
  `FieldClass::ScriptEncount` reads bytes 1..21 only.
- **Evidence:** decompile `FieldClass::ScriptEncount` (HIGH); ARM oracle on
  both libraries, 4 trailing-byte variants × 30 cases identical, negative
  control sensitive (Oracle). Tool: FFArchitect `tools/oracle_checks.py
  --check encount-trailing-byte`.
- **Proposed FFOracle change:** `ffd/events/opcodes.py` 0x50 description
  "22 bytes" → "22 bytes read; retail packets carry one unread trailing byte
  (23 bytes)"; add the 23-byte form to the handover vectors; discoveries-log
  row; note in `docs/formats/events.md`.

## U2 Battle-driver common event (FFOracle, FFSeraph) — proposed

- **Finding:** each story bank has exactly one event containing `0x50`: map
  `N:x:10000`, event ID 257, all operands indirect through work-bank (bank 2)
  variables 0..6. Story battles write those variables (mostly `0x6b` bulk
  writes) and CallEvent 257; weighted random battles roll, branch and join at
  one call. 421 retail calls; 374 resolve statically to constant formations.
- **Evidence:** retail corpus scan of all 1,679 maps (Corpus, both releases);
  FFArchitect `ffarchitect/battle_calls.py`.
- **FFOracle:** document the driver convention in `docs/formats/battles.md`
  / `events.md`; optional corpus table of (map, event, block) → formation
  candidates.
- **FFSeraph:** the same table lets a runtime stopper in a battle be traced
  to every site that starts it (for example formation 158 → `0:5:2625`,
  `7:5:1105`, `8:3:1140`).

## U3 Story bank is not always the map pack group (FFOracle) — open research

- **Finding:** 114 encounter-area and story references name formation IDs
  absent from the map's pack-group bank but present in other banks (packs
  14:1, 9:4, 0:5, 14:2, 12:4, 7:2, 0:4, 3:1).
- **Status:** W1 decode task (which story banks load each map). Until then,
  FFArchitect labels the pack group as a *candidate* bank and reports
  mismatches.

## U4 system_message.msd section 1 (FFOracle) — proposed

- **Finding:** the only 1.1.9 → 1.2.0 core-asset difference is one string in
  `system_message.msd` TOC section 1 (staff credits: the operations-lead
  entry). FFOracle's `parse_system_message_msd` does not parse section 1.
- **Proposed FFOracle change:** name section 1 as credits text in
  `SYSTEM_MESSAGE_SECTIONS` (parse optional), and record the release delta.

## U5 `ffd/text/parser.parse_msd` misreads story messages (FFOracle) — proposed

- **Finding:** it assumes u8 length prefixes; story `msgN.msd` uses a
  u16BE record count and 12 u16BE-length, NUL-terminated UTF-8 slots per
  record. FFArchitect's `messages.py` and an independent test reader agree on
  the latter for every retail bank.
- **Proposed FFOracle change:** replace or deprecate `parse_msd` for story
  banks.

## U6 OBB repack is payload-exact, not byte-exact (FFOracle) — open

- **Finding:** a no-op repack of the 1.2.0 OBB keeps all 2,533 payloads
  identical and in order, but the container is 9,163 bytes larger.
- **Status:** a layout-preserving repack would reduce device risk; needs an
  owner decision on whether FFOracle's repacker should preserve the original
  chunk layout.
