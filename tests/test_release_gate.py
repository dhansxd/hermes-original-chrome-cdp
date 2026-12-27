import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.release_gate import checklist, evaluate, read, TASKS, CASES


class ReleaseGate(unittest.TestCase):
    def test_all_identifiers_present_once(self):
        tasks, cases = read()
        self.assertEqual(set(tasks), TASKS)
        self.assertEqual(set(cases), CASES)
        self.assertEqual((len(tasks), len(cases)), (43, 44))
        self.assertNotIn('T44', tasks)
        self.assertNotIn('V45', cases)
        with self.assertRaises(ValueError):
            evaluate(tasks, dict(cases, V45='LULUS'))
        with self.assertRaises(ValueError):
            checklist(list(tasks.items()) + list(tasks.items())[:1], TASKS)
        with self.assertRaises(ValueError):
            checklist(list(cases.items())[1:], CASES)

    def test_partial_or_unavailable_is_not_passed(self):
        tasks = {k: True for k in TASKS}
        cases = {k: 'LULUS' for k in CASES}
        for state in ('PARSIAL', 'TERHALANG', 'GAGAL'):
            result = evaluate(tasks, dict(cases, V35=state))
            self.assertEqual((result['G5'], result['G6']), ('hold', 'hold'))
        result = evaluate(dict(tasks, T41=False), dict(cases, V40='TERHALANG'))
        self.assertEqual((result['G5'], result['G6']), ('requires_review', 'hold'))
        self.assertEqual(evaluate(tasks, cases)['G6'], 'requires_review')
