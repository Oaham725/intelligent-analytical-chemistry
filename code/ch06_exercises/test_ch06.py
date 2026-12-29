"""第6章代码实践的单元检查。从仓库根目录运行：python code/ch06_exercises/test_ch06.py -v"""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ch06 as lab  # noqa: E402

lab.RDLogger.DisableLog('rdApp.*')   # 无效 SMILES 的报错由测试自己断言，不必刷屏


class ChemicalInvariants(unittest.TestCase):
    def test_invalid_structure_rejected(self):
        with self.assertRaises(ValueError):
            lab.parse_molecule('not SMILES')

    def test_atom_permutation_invariant(self):
        mol = lab.parse_molecule('CC(O)C(=O)O')
        other = lab.Chem.RenumberAtoms(mol, list(reversed(range(mol.GetNumAtoms()))))
        self.assertEqual(lab.path_fingerprint(mol), lab.path_fingerprint(other))

    def test_isomer_distinction(self):
        self.assertNotEqual(lab.path_fingerprint(lab.parse_molecule('CCO')),
                            lab.path_fingerprint(lab.parse_molecule('COC')))

    def test_stereo_encoding(self):
        a, b = map(lab.parse_molecule, ['C[C@H](O)C(=O)O', 'C[C@@H](O)C(=O)O'])
        self.assertEqual(lab.MORGAN.GetFingerprint(a), lab.MORGAN.GetFingerprint(b))
        self.assertNotEqual(lab.CHIRAL.GetFingerprint(a), lab.CHIRAL.GetFingerprint(b))

    def test_empty_similarity(self):
        self.assertEqual(lab.set_tanimoto(set(), set()), 1.0)
        self.assertEqual(lab.set_tanimoto({'C'}, set()), 0.0)

    def test_acyclic_scaffold_policy(self):
        self.assertEqual(lab.scaffold_key(lab.parse_molecule('CCO')), 'ACYCLIC')
        self.assertEqual(lab.scaffold_key(lab.parse_molecule('Cc1ccccc1')), 'c1ccccc1')

    def test_reflection_keeps_distances_and_flips_volume(self):
        # 一个不共面的四点：中心在原点，三个邻居不共面
        points = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.], [0.2, 0.3, 1.]])
        max_diff, volume, mirrored = lab.reflection_check(points, 0, [1, 2, 3])
        self.assertLess(max_diff, 1e-12)
        self.assertAlmostEqual(volume, -mirrored)
        self.assertNotAlmostEqual(volume, 0.0)


class SplitsAndModels(unittest.TestCase):
    def test_split_isolation_and_repeatability(self):
        identities = np.array(['a', 'a', 'b', 'c', 'd', 'e', 'f', 'g'])
        scaffolds = np.array(['x', 'x', 'x', 'y', 'z', 'z', 'w', 'v'])
        for seed in [42, 43, 44]:
            for name, (train, test) in lab.make_splits(identities, scaffolds, seed).items():
                self.assertFalse(set(identities[train]) & set(identities[test]))
                if name == 'scaffold':
                    self.assertFalse(set(scaffolds[train]) & set(scaffolds[test]))
                np.testing.assert_array_equal(test, lab.make_splits(identities, scaffolds, seed)[name][1])

    def test_training_only_neighbor(self):
        fps = [lab.MORGAN.GetFingerprint(lab.parse_molecule(s)) for s in ['CCO', 'CCO', 'c1ccccc1']]
        similarity, indices = lab.nearest_training(fps, np.array([2]), np.array([0, 1]))
        self.assertTrue(all(i == 2 for i in indices))
        self.assertTrue(all(s < 1 for s in similarity))

    def test_large_group_detection(self):
        groups = ['big'] * 30 + ['mid'] * 5 + [f'g{i}' for i in range(65)]
        self.assertEqual(lab.large_groups(groups, share=0.05), {'big': 30, 'mid': 5})
        self.assertEqual(lab.large_groups(groups, share=0.10), {'big': 30})

    def test_model_grid_is_two_by_two_plus_baseline(self):
        names = [name for name, _, _ in lab.build_models(seed=0)]
        self.assertEqual(names, ['mean', 'descriptor_ridge', 'descriptor_rf', 'morgan_ridge', 'morgan_rf'])
        kinds = {name: kind for name, _, kind in lab.build_models(seed=0)}
        self.assertEqual(kinds['descriptor_rf'], 'descriptor')
        self.assertEqual(kinds['morgan_ridge'], 'morgan')

    def test_summary_separates_large_group_repeats(self):
        import pandas as pd
        rows = []
        for seed, flag, value in [(1, '', 1.0), (2, '', 1.2), (3, 'ACYCLIC', 2.0)]:
            rows.append({'seed': seed, 'split': 'scaffold', 'model': 'morgan_rf', 'RMSE': value, 'MAE': value,
                         'R2': 0.0, 'n_test': 100, 'large_groups_in_test': flag})
        overall, stratified = lab.summarize(pd.DataFrame(rows))
        self.assertAlmostEqual(overall.RMSE_mean.iloc[0], 1.4)
        without = stratified[~stratified.large_group_in_test].iloc[0]
        with_big = stratified[stratified.large_group_in_test].iloc[0]
        self.assertAlmostEqual(without.RMSE_mean, 1.1)
        self.assertEqual(int(with_big.n_repeats), 1)


if __name__ == '__main__':
    unittest.main()
