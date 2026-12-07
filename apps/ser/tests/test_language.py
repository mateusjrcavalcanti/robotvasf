import time
import unittest

from runtime.executor import Executor, Program, Calculation
from runtime.native.display import WebDisplay
from runtime.learning import steps_for_turn


def calculation(function, *values):
    return {"operation": "operator", "function": function, "values": list(values)}


class LanguageTests(unittest.TestCase):
    def test_signed_stepper_degrees_preserve_direction(self):
        self.assertEqual(steps_for_turn(90, "clockwise"), 1024)
        self.assertEqual(steps_for_turn(-90, "clockwise"), -1024)
        self.assertEqual(steps_for_turn(-90, "counterclockwise"), 1024)
        with self.assertRaises(ValueError):
            steps_for_turn(1801, "clockwise")

    def test_procedure_arguments_return_and_global_scope(self):
        display = WebDisplay()
        executor = Executor(display)
        program = Program.model_validate({"version": 1, "variables": ["n"], "procedures": [{
            "name": "dobro", "parameters": ["n"], "returns": True,
            "return_value": calculation("MULTIPLY", {"operation": "variable.get", "name": "n"}, 2),
        }], "operations": [
            {"operation": "variable.set", "name": "n", "value": 99},
            {"operation": "display.show_text", "text": calculation("JOIN",
                {"operation": "procedure.value", "name": "dobro", "arguments": [4]},
                " / ", {"operation": "variable.get", "name": "n"})},
        ]})
        executor.start(executor.upload(program))
        self.assertEqual(display.text, "8 / 99")

    def test_remaining_toolbox_operators_and_short_circuit(self):
        executor = Executor(WebDisplay())
        for function, values, expected in (
            ("ROOT", [9], 3), ("ABS", [-3], 3), ("NEG", [4], -4),
            ("ROUNDUP", [2.1], 3), ("ROUNDDOWN", [2.9], 2), ("ROUND", [2.1], 2),
            ("MODULO", [7, 3], 1), ("CONSTRAIN", [9, 0, 4], 4),
            ("RANDOM_INT", [3, 3], 3), ("POW10", [2], 100),
            ("JOIN", [], ""),
        ):
            with self.subTest(function=function):
                self.assertEqual(executor.value(Calculation.model_validate(calculation(function, *values))), expected)
        invalid = calculation("DIVIDE", 1, 0)
        for expression, expected in ((calculation("AND", False, invalid), False),
                                     (calculation("OR", True, invalid), True),
                                     (calculation("TERNARY", True, 7, invalid), 7)):
            self.assertEqual(executor.value(Calculation.model_validate(expression)), expected)

    def test_timer_runs_once_relative_to_each_execution(self):
        executor = Executor(WebDisplay())
        program = Program.model_validate({"version": 1, "variables": ["x"], "events": [
            {"event": "start", "body": [{"operation": "variable.set", "name": "x", "value": 0},
                                         {"operation": "system.wait", "seconds": .12}]},
            {"event": "timer", "seconds": .03, "body": [{"operation": "variable.change", "name": "x", "value": 1}]},
        ]})
        identifier = executor.upload(program)
        for _ in range(2):
            start = time.monotonic()
            executor.start(identifier)
            self.assertGreaterEqual(time.monotonic() - start, .1)
            self.assertEqual(executor.variable("x"), 1)

    def test_stop_in_timer_interrupts_other_event(self):
        executor = Executor(WebDisplay())
        program = Program.model_validate({"version": 1, "events": [
            {"event": "start", "body": [{"operation": "system.wait", "seconds": 20}]},
            {"event": "timer", "seconds": .02, "body": [{"operation": "system.stop"}]},
        ]})
        start = time.monotonic()
        executor.start(executor.upload(program))
        self.assertLess(time.monotonic() - start, 1)
        self.assertEqual(executor.status()["status"], "cancelled")

    def test_failure_in_event_cancels_siblings_and_reports_failed(self):
        executor = Executor(WebDisplay())
        program = Program.model_validate({"version": 1, "events": [
            {"event": "start", "body": [{"operation": "control.forever", "body": []}]},
            {"event": "timer", "seconds": .01, "body": [{"operation": "system.wait", "seconds": -1}]},
        ]})
        with self.assertRaises(ValueError):
            executor.start(executor.upload(program))
        self.assertEqual(executor.status()["status"], "failed")

    def test_procedure_calls_are_validated_before_acceptance(self):
        executor = Executor(WebDisplay())
        for operation in ({"operation": "procedure.call", "name": "missing", "arguments": []},
                          {"operation": "procedure.return", "value": 1}):
            with self.assertRaises(ValueError):
                executor.upload(Program.model_validate({"version": 1, "operations": [operation]}))
