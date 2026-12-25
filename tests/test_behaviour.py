"""What monsters do in battle: scripts as blocks, words and forms, the project, and the window."""
import json
import struct
import unittest
from pathlib import Path
from unittest.mock import patch

from test_records import COUNT, Base, WindowTests, script_file, text_file
from ffarchitect.games.ffd import behaviour as B
from ffarchitect.games.ffd import behaviour_forms as F
from ffarchitect.games.ffd import behaviour_ready as R
from ffarchitect.games.ffd import behaviour_words as W
from ffarchitect.games.ffd import comparison as C
from ffarchitect.games.ffd.behaviour_edits import script_uses
from ffarchitect.games.ffd.project import Project
from ffarchitect.games.ffd.record_files import read_texts, with_scripts

ATTACK, WAIT, OVER = bytes.fromhex("64000001"), b"\x02\x0a", B.OVER
STEP = {name: B.Step(raw) for name, raw in (("attack", ATTACK), ("wait", WAIT), ("over", OVER))}
LOW = R.test("hp", number=30)
SWITCH = R.test("switch", switch=70)


def rel(distance):
    return struct.pack(">h", distance)


def record(main, hooks=(-1, -1, -1, -1), more=b""):
    return struct.pack(">4h", *hooks) + main + more


def outcomes(block, answers):
    """The steps that run when each test in turn is answered so."""
    done, answers = [], iter(answers)

    def run(items):
        for item in items:
            if isinstance(item, B.When):
                way = item.then if all(next(answers) for _test in item.tests) else item.otherwise
                if (found := run(way)) is not None:
                    return found
            elif isinstance(item, B.Repeat):
                while (found := run(item.block)) == 0:
                    pass
                if found is not None:
                    return found - 1 if type(found) is int else found
            elif isinstance(item, B.Again):
                return item.outer
            else:
                done.append(item.raw)
                if B.ends((item,)):
                    return "over"
        return None
    run(block)
    return done


class BlockTests(unittest.TestCase):
    def test_code_becomes_blocks_and_code_again(self):
        # when low: attack and over; otherwise wait; then attack
        code = record(LOW + rel(2 + len(ATTACK) + 1) + ATTACK + OVER + WAIT + ATTACK + OVER)
        parts = B.read_record(code)
        self.assertEqual(parts, {B.TURN: (B.When((LOW,), (STEP["attack"], STEP["over"])), STEP["wait"], STEP["attack"], STEP["over"])})
        self.assertEqual(B.write_record(parts), code)

    def test_otherwise_and_what_follows_both(self):
        block = (B.When((LOW, SWITCH), (STEP["attack"],), (STEP["wait"],)), STEP["attack"], STEP["over"])
        made = B.write_record({B.TURN: block, B.HIT: (STEP["wait"],), B.FALLS: (STEP["wait"], STEP["over"])})
        self.assertEqual(B.read_record(made), {B.TURN: block, B.HIT: (STEP["wait"], STEP["over"]), B.FALLS: (STEP["wait"], STEP["over"])})
        hooks = struct.unpack(">4h", made[:8])
        self.assertEqual((hooks[0], hooks[2]), (-1, -1))
        self.assertEqual(made[2 + hooks[1]:4 + hooks[1]], WAIT)       # a hook counts from its own word

    def test_ways_that_meet_are_shown_once(self):
        # low: jump to the end part; switch: jump there too; else wait. All meet at "attack, over".
        tail = ATTACK + OVER
        third = WAIT
        second = SWITCH + rel(2 + 3) + b"\x01" + rel(2 + len(third)) + third
        code = record(LOW + rel(2 + 3) + b"\x01" + rel(2 + len(second)) + second + tail)
        block = B.read_record(code)[B.TURN]
        self.assertEqual(sum(item.raw == ATTACK for item, _test in B.every(block)), 1)
        for answers, expected in (((True,), [ATTACK, OVER]), ((False, True), [ATTACK, OVER]), ((False, False), [WAIT, ATTACK, OVER])):
            self.assertEqual(outcomes(block, answers), expected)

    def test_a_loop_is_a_repeat(self):
        # attack; when low: over; back to the attack
        body = ATTACK + LOW + rel(3) + OVER + b"\x01"
        code = record(body + rel(-len(body)))
        block = B.read_record(code)[B.TURN]
        self.assertEqual(block, (B.Repeat((STEP["attack"], B.When((LOW,), (STEP["over"],)), B.Again())),))
        self.assertEqual(B.write_record({B.TURN: block}), code)
        self.assertEqual(outcomes(block, (False, False, True)), [ATTACK] * 3 + [OVER])
        self.assertFalse(B.endless(block))
        self.assertTrue(B.endless((B.Repeat((STEP["wait"], B.Again())), STEP["over"])))
        self.assertTrue(B.endless((B.Repeat((B.When((LOW,), (B.Again(),), (B.Again(),)),)),)))
        self.assertFalse(B.endless((B.Repeat((B.Repeat((B.When((LOW,), (B.Again(1),)),)), STEP["over"])),)))
        self.assertTrue(B.endless((B.Repeat((B.Repeat((B.When((LOW,), (B.Again(1),)), B.Again())), STEP["over"])),)))
        with self.assertRaisesRegex(ValueError, "outside a repeat"):
            B.write_record({B.TURN: (B.Again(),)})

    def test_what_does_not_fit(self):
        for code in (record(b"\x01" + rel(500)), record(ATTACK[:2])):
            with self.assertRaises(ValueError):
                B.read_record(code)
        with self.assertRaisesRegex(ValueError, "too long"):
            B.write_record({B.TURN: (STEP["wait"],) * 20000})

    def test_the_project_file_keeps_blocks(self):
        parts = {B.TURN: (B.Repeat((B.When((LOW, SWITCH), (STEP["over"],), (STEP["wait"],)), B.Again())),), B.START: (STEP["wait"],)}
        stored = json.loads(json.dumps(B.parts_to_json(parts)))
        self.assertEqual(B.parts_from_json(stored), parts)
        for broken in ([ATTACK.hex() + "00"], [LOW.hex()], ["zz"], [{"again": 0}], [{"when": [], "do": []}], [{"when": [ATTACK.hex()], "do": []}],
                       [{"when": [LOW.hex() + "0000"], "do": []}], [5], [""], ["0100"]):
            with self.assertRaises(ValueError, msg=str(broken)):
                B.parts_from_json({B.TURN: broken})
        with self.assertRaises(ValueError):
            B.parts_from_json({"noon": []})

    def test_places(self):
        block = (B.When((LOW,), (STEP["wait"],), (STEP["attack"],)), STEP["over"])
        self.assertEqual(B.block_at(block, ((0, "otherwise"),)), (STEP["attack"],))
        self.assertEqual(B.replaced(block, ((0, "then"),), 0, 1, ()), (B.When((LOW,), (), (STEP["attack"],)), STEP["over"]))
        self.assertEqual(B.replaced(block, (), 1, 0, (STEP["wait"],))[1:], (STEP["wait"], STEP["over"]))


class WordTests(unittest.TestCase):
    def test_every_kind_reads_what_it_makes(self):
        names = W.Names()
        for kinds, read in ((W.STEPS, None), (W.TESTS, W.read_test)):
            for kind in kinds:
                values = {**kind.start, **({"text": 7} if "text" in kind.start else {})}
                raws = kind.make(values)
                found = read(raws[0]) if read else W.read_steps(tuple(map(B.Step, raws)), 0)[:2]
                self.assertEqual((found[0].key, dict(found[1])), (kind.key, values))
                self.assertTrue(kind.words(values, names))
                for raw in raws:
                    self.assertEqual(B.checked(raw, read is not None), raw)

    def test_lines(self):
        block = (*R.step("say", text=5), B.When((LOW, R.test("chance", percent=40)), tuple(R.step("target", target=0xfa) + R.step("use")),
                                                (B.Repeat((STEP["wait"], B.When((SWITCH,), (B.Again(),)))),)), STEP["over"])
        self.assertEqual(W.lines(block, W.Names()), [
            "Say (bottom): text 5", "When HP is at most 30 % and a chance of 40 % comes true:", "    Aim at who hit it last", "    Use Attack",
            "Otherwise:", "    Again and again:", "        Wait 10 frames", "        When battle switch 70 is on:",
            "            Once more from the start of the repeat", "It is done here"])
        self.assertEqual(W.slices(block), [(0, 3), (3, 1), (4, 1)])

    def test_the_other_way_round_and_what_has_no_form(self):
        mirrored = bytes.fromhex("090100000000140505000100 64".replace(" ", ""))      # 20 >= rand(1..100)
        kind, values = W.read_test(mirrored)
        self.assertEqual((kind.key, values), ("chance", {"percent": 20}))
        kind, _values = W.read_test(bytes.fromhex("0905000007"))
        self.assertIs(kind, W.OTHER_TEST)
        self.assertIn("Shake the screen", W.step_words((B.Step(bytes.fromhex("32010203")),), 0, W.Names()))

    def test_ready_made(self):
        start = {B.TURN: (STEP["attack"], STEP["over"])}
        parts = {"odds": B.TURN, "last chance": B.TURN, "second phase": B.TURN, "every turns": B.TURN, "strikes back": B.HIT,
                 "speaks": B.START, "last words": B.FALLS, "runs": B.TURN}
        self.assertEqual({kind.key for kind in R.READY}, set(parts))
        made = start
        for kind in R.READY:
            values = {**kind.start, **({"text": 3} if "text" in kind.start else {})}
            own = kind.make(start, values)
            self.assertEqual([part for part in B.PARTS if own.get(part) != start.get(part)], [parts[kind.key]])
            again = B.read_record(B.write_record(own))
            self.assertEqual(again, {part: B.closed(block) for part, block in own.items()})
            made = kind.make(made, values)
        numbers = {W.instruction(item.raw).args["dst_key"] for item, test in B.every(made[B.TURN])
                   if not test and item.raw[0] == 8 and item.raw[1] == W.OWN}
        self.assertEqual(numbers, {1, 2, 3})                         # each rule remembers in a number of its own
        self.assertFalse(any(b"\x0f\0\3" == item.raw for item, _ in B.every(R.READY[1].make(start, R.READY[1].start)[B.TURN])))


class ScriptFileTests(unittest.TestCase):
    def test_other_scripts_stay(self):
        from ffd.bsc.container import parse_bsc
        data = script_file()
        self.assertEqual(with_scripts(data, ()), data)
        new = B.write_record({B.TURN: (STEP["attack"],)})
        made, old = parse_bsc(with_scripts(data, ((1, new), (700, new)))), parse_bsc(data)
        body = lambda file, bank, ident: (lambda r: file.data[r.offset:r.end])(file.record(bank, ident))
        self.assertEqual([body(made, 0, 1), body(made, 0, 700)], [new, new])
        self.assertEqual([body(made, 0, i) for i in (0, 2, 3, 1000)], [body(old, 0, i) for i in (0, 2, 3, 1000)])
        self.assertEqual(body(made, 1, 5), body(old, 1, 5))
        with self.assertRaisesRegex(ValueError, "no room"):
            with_scripts(data, ((1025, new),))


def monster_scripts():
    """The scripts of the fixture's four monsters: 1 attacks, 2 uses spell 2 when low, the others do nothing."""
    data = script_file()
    turn = lambda *steps: B.write_record({B.TURN: steps})
    return with_scripts(data, ((0, turn()), (1, turn(STEP["attack"])), (2, turn(B.When((LOW,), tuple(R.step("use", action=(1, 2)))))), (3, turn())))


class BehaviourBase(Base):
    def setUp(self):
        super().setUp()
        (self.source / "bsc.dat").write_bytes(monster_scripts())
        self.project = Project(self.source)


class ProjectTests(BehaviourBase):
    def test_a_behaviour_goes_through_the_project_file_and_the_build(self):
        project = self.project
        old = project.behaviour(1)
        self.assertEqual(old, {B.TURN: (STEP["attack"], STEP["over"])})
        number = project.battle_text("Now I am angry!")
        self.assertEqual((number, project.battle_text("Now I am angry!"), project.battle_text("en battle_messages 1")), (COUNT, COUNT, 1))
        parts = {**old, B.HIT: (*R.step("say", text=number), STEP["attack"])}
        project.set_behaviour(1, parts, expected_current=old)
        with self.assertRaisesRegex(ValueError, "changed since"):
            project.set_behaviour(1, old, expected_current=old)
        self.assertEqual(project.structural_changes(), ["1 new battle text", "1 monster behaves differently in battle"])
        project.save(self.root / "p.ffarchitect")
        stored = json.loads((self.root / "p.ffarchitect").read_text(encoding="utf-8"))
        self.assertEqual((stored["version"], stored["behaviour_edits"]["values"]["1"]["hit"]), (20, ["0f0004", "11", "10", "64000001"]))
        again = Project.load(self.root / "p.ffarchitect")
        self.assertEqual((again.behaviour(1), again.record_text("battle_messages", COUNT)), (parts, ("Now I am angry!", "")))
        (self.root / "made").mkdir()
        again.build(self.root / "made" / "game")
        report = json.loads((self.root / "made" / "game" / "ffarchitect-compatibility.json").read_text())
        self.assertEqual([item["file"] for item in report["changed_files"]], ["bsc.dat", "system_message.msd"])
        built = (self.root / "made" / "game" / "bsc.dat").read_bytes()
        from ffd.bsc.container import parse_bsc
        self.assertEqual(B.read_record(built, parse_bsc(built).record(0, 1).offset)[B.HIT], (*parts[B.HIT], STEP["over"]))
        texts = read_texts((self.root / "made" / "game" / "system_message.msd").read_bytes(), "battle_messages")
        self.assertEqual(set(texts[COUNT]), {b"Now I am angry!"})
        for version, message in ((19, "Invalid name|Invalid behaviours"), (21, "[Uu]nsupported|Invalid")):
            (self.root / "q.ffarchitect").write_text(json.dumps({**stored, "version": version}), encoding="utf-8")
            with self.assertRaises(ValueError):
                Project.load(self.root / "q.ffarchitect")
        (self.source / "bsc.dat").write_bytes(script_file())
        with self.assertRaisesRegex(ValueError, "scripts changed"):
            Project.load(self.root / "p.ffarchitect")

    def test_the_games_behaviour_again_leaves_no_trace(self):
        project = self.project
        old = project.behaviour(2)
        project.set_behaviour(2, {**old, B.FALLS: (STEP["wait"],)})
        self.assertTrue(project.has_own_behaviour(2))
        project.set_behaviour(2, old)
        self.assertEqual((project.behaviour_edits, project.structural_changes()), ({}, []))
        project.set_behaviour(2, {})
        self.assertEqual(project.behaviour(2), {})
        project.set_behaviour(2, None)
        self.assertEqual(project.behaviour(2), old)

    def test_what_is_refused(self):
        for parts, message in (({B.TURN: (B.Repeat((B.Again(),)),)}, "stand still"), ({B.TURN: tuple(R.step("say", text=99))}, "no battle text 99")):
            with self.assertRaisesRegex(ValueError, message):
                self.project.set_behaviour(1, parts)
        for monster in (COUNT, -1, "1"):
            with self.assertRaisesRegex(ValueError, "no monster"):
                self.project.set_behaviour(monster, {})
        with self.assertRaisesRegex(ValueError, "Enter a text"):
            self.project.battle_text(" ")
        self.assertEqual(self.project.behaviour_edits, {})

    def test_new_monsters_and_what_they_use(self):
        project = self.project
        new = project.add_record("monsters", 2, "Big one")
        self.assertEqual(project.behaviour(new), project.behaviour(2))
        spell = project.add_record("magic", 1, "Own spell")
        self.assertEqual(project.record_users("magic", spell), [])
        project.set_behaviour(new, {B.TURN: tuple(R.step("use", action=(1, spell)))})
        with self.assertRaisesRegex(ValueError, "still used in 1 place"):
            project.delete_record("magic", spell)
        project.save(self.root / "p.ffarchitect")
        self.assertEqual(Project.load(self.root / "p.ffarchitect").behaviour(new), project.behaviour(new))
        self.assertIn((0, new, ("magic", spell), "uses it in battle"), script_uses(project.effective_scripts_file()))
        project.delete_record("monsters", new)
        self.assertEqual(project.behaviour_edits, {})
        project.delete_record("magic", spell)

    def test_unused_texts_go(self):
        project = self.project
        first, second = project.battle_text("One"), project.battle_text("Two")
        project.set_behaviour(1, {B.TURN: tuple(R.step("say", text=first))})
        project.drop_battle_texts()
        self.assertEqual([len(project.record_texts("battle_messages")), project.record_text("battle_messages", first)[0]], [COUNT + 1, "One"])
        project.set_behaviour(1, None)
        project.drop_battle_texts()
        self.assertEqual((project.name_edits, second), ({}, COUNT + 1))

    def test_compare_and_take_over(self):
        other = Project(self.source)
        number = other.battle_text("Hello there")
        other.set_behaviour(1, {B.TURN: tuple(R.step("say", text=number))})
        new = other.add_record("monsters", 1, "Big one")
        other.set_behaviour(new, {B.HIT: (STEP["wait"],)})
        changes = C.Comparison(other, self.project).run()
        self.assertEqual([(change.kind, change.where) for change in changes],
                         [("new records", ("battle_messages",)), ("new records", ("monsters",)), ("behaviour", (1,))])
        with self.assertRaisesRegex(ValueError, "Nothing was changed: There is no battle text"):
            C.take_over(self.project, changes[2:])
        C.take_over(self.project, changes)
        self.assertEqual((self.project.behaviour_edits, self.project.name_edits), (other.behaviour_edits, other.name_edits))
        back = C.Comparison(Project(self.source), self.project).run()
        with self.assertRaisesRegex(ValueError, "still uses it"):
            C.take_over(self.project, back[:1])
        C.take_over(self.project, back)
        self.assertEqual((self.project.behaviour_edits, self.project.name_edits, self.project.database_edits), ({}, {}, {}))


class BehaviourWindowTests(BehaviourBase):
    app = WindowTests.app

    def window(self, monster=1):
        app, _database = self.app()
        window = app.open_behaviours(monster)
        self.assertFalse(self.error.called, self.error.call_args)
        return app, window

    def rows(self, window):
        found = []

        def walk(parent, depth):
            for row in window.tree.get_children(parent):
                found.append("  " * depth + window.tree.item(row, "text"))
                walk(row, depth + 1)
        walk("", 0)
        return found

    def pick(self, window, text):
        row = next(row for row in window.rows if window.tree.item(row, "text") == text)
        window.tree.selection_set(row)
        window.enable()

    def answer(self, name, result):
        return patch(f"ffarchitect.games.ffd.behaviour_window.{name}", **{"return_value.show.return_value": result})

    def kind(self, key):
        return next(kind for kind in W.STEPS if kind.key == key)

    def test_lines_are_added_changed_moved_and_undone(self):
        app, window = self.window()
        self.assertEqual(self.rows(window), ["Use Attack", "It is done here"])
        with patch("ffarchitect.games.ffd.behaviour_window.ask_test", return_value=LOW):
            self.pick(window, "Use Attack")
            window.add_when()
        with self.answer("KindDialog", (self.kind("say"), {"text": "I am hurt!", "place": "top", "close": True})):
            window.add_step()                                        # into the new "when", which is selected
        self.assertEqual(self.rows(window), ["When HP is at most 30 %:", "  Say (top): \u201cI am hurt!\u201d", "  \u2026", "Use Attack", "It is done here"])
        self.assertEqual(window.monsters.tree.set(window.monsters.tree.selection()[0], "c2"), "changed")
        self.pick(window, "Use Attack")
        window.move(-1)
        self.assertEqual(self.rows(window)[1:4], ["  Say (top): \u201cI am hurt!\u201d", "  Use Attack", "  \u2026"])
        window.move(-1)
        self.assertEqual(self.rows(window)[1:3], ["  Use Attack", "  Say (top): \u201cI am hurt!\u201d"])
        window.move(-1)
        self.assertEqual(self.rows(window)[0], "Use Attack")
        window.move(1)
        self.assertEqual(self.rows(window)[1], "  Use Attack")
        for _ in range(2):
            window.move(1)
        self.assertEqual(self.rows(window), ["When HP is at most 30 %:", "  Say (top): \u201cI am hurt!\u201d", "  \u2026", "Use Attack", "It is done here"])
        self.pick(window, "When HP is at most 30 %:")
        with self.answer("KindDialog", (self.kind("wait"), {"frames": 5})):
            window.add_otherwise()
        self.assertEqual(window.tree.item(window.tree.selection()[0], "text"), "Wait 5 frames")
        self.pick(window, "When HP is at most 30 %:")
        with self.answer("WhenDialog", (LOW, SWITCH)):
            window.change()
        self.assertEqual(self.rows(window)[0::3], ["When HP is at most 30 % and battle switch 70 is on:", "Otherwise:", "Use Attack"])
        self.pick(window, "Wait 5 frames")
        with self.answer("KindDialog", (self.kind("wait"), {"frames": 9})):
            window.change()
        window.copy()
        self.pick(window, "It is done here")
        window.paste()
        self.assertEqual(self.rows(window)[-2:], ["Wait 9 frames", "It is done here"])
        self.assertEqual(self.project.record_texts("battle_messages")[COUNT:], [("I am hurt!", "")])
        steps = len(app.undo_stack)
        for _ in range(steps):
            app.undo()
        self.assertEqual((self.rows(window), self.project.behaviour_edits, self.project.name_edits), (["Use Attack", "It is done here"], {}, {}))
        for _ in range(steps):
            app.redo()
        self.assertEqual(self.rows(window)[-2:], ["Wait 9 frames", "It is done here"])
        self.assertFalse(self.error.called)

    def test_deleting_copying_a_monster_and_the_games_again(self):
        app, window = self.window(2)
        self.pick(window, "When HP is at most 30 %:")
        window.delete()
        self.assertTrue(self.askokcancel.called)
        self.assertEqual(self.rows(window), ["It is done here"])
        self.assertIn("never does anything", window.warning.get())
        with patch("ffarchitect.games.ffd.behaviour_window.choose_label", side_effect=lambda _parent, _title, options: next(
                label for label, number in options.items() if number == 1)):
            window.copy_from()
        self.assertEqual(self.rows(window), ["Use Attack", "It is done here"])
        window.reset()
        self.assertFalse(self.project.has_own_behaviour(2))
        self.assertEqual(str(window.reset_button["state"]), "disabled")
        window.show(1, B.HIT)
        self.assertEqual((self.rows(window), window.tabs[B.HIT]["text"]), (["\u2026"], "When it was hit (nothing)"))
        window.query.set("nobody")
        window.query.set("")
        self.assertEqual(app.open_behaviours(3), window)
        self.assertEqual(window.monster, 3)

    def test_ready_made_shows_the_part_it_fills(self):
        _app, window = self.window()
        kind = next(kind for kind in R.READY if kind.key == "last words")
        with self.answer("ReadyDialog", (kind, {"text": "I will be back."})):
            window.add_ready()
        self.assertEqual((window.part, self.rows(window)), (B.FALLS, ["Say (bottom): \u201cI will be back.\u201d", "\u2026"]))
        self.assertEqual(window.tabs[B.FALLS]["text"], "When it falls")

    def test_a_refused_change_leaves_all_as_it_was(self):
        _app, window = self.window()
        with self.answer("KindDialog", (self.kind("say"), {"text": " ", "place": "top", "close": True})):
            window.add_step()
        self.assertTrue(self.error.called)
        self.assertEqual((self.project.behaviour_edits, self.project.name_edits, window.app.undo_stack), ({}, {}, []))

    def test_forms_give_back_what_they_show(self):
        app, window = self.window()
        for kinds in (W.STEPS, W.TESTS, R.READY):
            dialog = F.KindDialog(window, app, "Test", kinds)
            for kind in kinds:
                dialog.tree.selection_set(kind.key)
                dialog.kind_chosen()
                if "text" in kind.start and kind.start["text"] is None and "can stay empty" not in kind.fields[0].label + kind.fields[-1].label + (
                        kind.fields[1].label if len(kind.fields) > 1 else ""):
                    with self.assertRaisesRegex(ValueError, "Enter a text"):
                        dialog.form.values()
                    dialog.form.boxes["text"].put("A text")
                    dialog.form.boxes["text"].first = ""
                    self.assertEqual(dialog.form.values()["text"], "A text")
                elif kind.key == "look":
                    self.assertEqual(dialog.form.values(), {**kind.start})
                elif kind.key != "runs":                             # its text is one that the fixture does not have
                    self.assertEqual(dialog.values(), (kind, kind.start))
            dialog.destroy()

    def test_plain_numbers_and_wrong_ones(self):
        app, window = self.window()
        raw = bytes.fromhex("32010203")
        dialog = F.KindDialog(window, app, "Test", None, W.OTHER, {}, raw)
        self.assertEqual(dialog.values(), (W.OTHER, [raw]))
        dialog.form.fields[1][-1].set("9")
        self.assertEqual(dialog.values(), (W.OTHER, [bytes.fromhex("32010903")]))
        dialog.form.fields[1][-1].set("256")
        dialog.accept()
        self.assertIn("from 0 to 255", dialog.problem.get())
        dialog.tree.selection_set("number")
        dialog.kind_chosen()
        dialog.form.boxes["place"].first.set("16")
        dialog.accept()
        self.assertIn("from 0 to 15", dialog.problem.get())
        self.assertIsNone(dialog.result)
        dialog.destroy()
        when = F.WhenDialog(window, app, (LOW, SWITCH))
        when.remove()
        when.remove()
        self.assertEqual((when.values(), "has to stay" in when.problem.get()), ((SWITCH,), True))
        when.destroy()

    def test_usages_and_the_comparison_name_it(self):
        app, _window = self.window()
        from ffarchitect.games.ffd.comparison_words import Words
        self.assertEqual([use.record for use in self.project.record_users("magic", 2)], [("monsters", 2)])
        self.project.set_behaviour(1, {B.TURN: (STEP["wait"],)})
        change, = C.Comparison(Project(self.source), self.project).run()
        words = Words(app)
        self.assertEqual((words.title(change), words.short(change, change.after), words.target(change)), ("What it does in battle", "1 line", ("behaviour", 1)))
        self.assertEqual(words.lines(change, change.before), ["On its turn:", "    Use Attack", "    It is done here"])
        self.assertIn("En monsters 1", words.groups(change)[-1][1])


if __name__ == "__main__":
    unittest.main()
