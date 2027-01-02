import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.release_gate import checklist, evaluate, read, TASKS, CASES


class ReleaseGate(unittest.TestCase):
    def test_repository_checklist_and_candidate_pin(self):
        from scripts.release_gate import DOCS, ACTIVE_CASES, ACTIVE_TASKS, read_active
        from tempfile import TemporaryDirectory

        directory = DOCS.parents[1] / 'PRD-Original-Chrome'
        self.assertEqual(read_active(directory)['tasks_total'], len(ACTIVE_TASKS))
        result = Path(self.enterContext(TemporaryDirectory())) / 'candidate.csv'
        pin = 'a' * 40
        result.write_text('ID,status,revision\n' + ''.join(f'{case},PARSIAL,{pin}\n' for case in ACTIVE_CASES))
        self.assertTrue(read_active(directory, result, revision=pin)['candidate_verdicts'])
        with self.assertRaisesRegex(ValueError, 'revision'):
            read_active(directory, result, revision='b' * 40)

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

    def test_active_release_uses_the_current_ids_and_keeps_evidence_distinct(self):
        from tempfile import TemporaryDirectory
        from scripts.release_gate import read_active

        folder = Path(self.enterContext(TemporaryDirectory()))
        tasks = folder / '04-Backlog.md'
        cases = folder / '05-Verifikasi.md'
        audit = folder / '14-Matriks-Audit.csv'
        tasks.write_text(''.join(f'- [x] **T{n:02} · Test**\n' for n in (*range(1, 44), 46, 47)))
        cases.write_text(''.join(f'| V{n:02} | {"Ditarik:" if 45 <= n <= 47 else "Test"} | OK |\n'
                                 for n in range(1, 51)))
        evidence = 'ID,Status bukti (bukan skor produk)\n' + ''.join(
            f'V{n:02},{"Ditarik" if 45 <= n <= 47 else "Tercatat"}\n' for n in range(1, 51))
        audit.write_text(evidence, encoding='utf-8-sig')
        summary = read_active(folder)
        self.assertEqual((summary['tasks_total'], summary['tasks_checked']), (45, 45))
        self.assertEqual((summary['scenarios_total'], summary['G5']), (47, 'hold'))
        self.assertEqual(summary['audit_evidence'], {'Tercatat': 47})
        self.assertFalse(summary['candidate_verdicts'])
        result = folder / 'candidate.csv'
        rows = 'ID,status\n' + ''.join(f'V{n:02},LULUS\n' for n in (*range(1, 45), 48, 49, 50))
        result.write_text(rows)
        self.assertEqual(read_active(folder, result)['G5'], 'requires_review')
        result.write_text(rows.replace('V50,LULUS', 'V50,PARSIAL'))
        self.assertEqual(read_active(folder, result)['G5'], 'hold')
        result.write_text(rows.replace('V50,LULUS', 'V49,LULUS'))
        with self.assertRaises(ValueError):
            read_active(folder, result)
        tasks.write_text(tasks.read_text().replace('[x] **T47', '[ ] **T47'))
        self.assertEqual(read_active(folder)['pending'], ['T47'])
        for text in (evidence.replace('V49,', 'V50,'), evidence.replace('V46,Ditarik', 'V46,Tercatat'),
                     evidence.replace('V35,Tercatat', 'V35,')):
            audit.write_text(text)
            with self.assertRaises(ValueError):
                read_active(folder)
        audit.write_text(evidence)
        cases.write_text(cases.read_text().replace('V47 | Ditarik:', 'V47 | Test'))
        with self.assertRaises(ValueError):
            read_active(folder)
