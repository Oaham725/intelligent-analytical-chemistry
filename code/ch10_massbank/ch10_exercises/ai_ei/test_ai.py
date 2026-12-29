"""Run with python code/ch10_massbank/ch10_exercises/ai_ei/test_ai.py."""
import unittest
import predict as p


class ModelChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = p.load()
        cls.metrics, cls.rows, cls.pred = p.evaluate(cls.data)

    def test_structure_split(self):
        keys = {}
        for role, n, m in [('train',39,20), ('test',8,4)]:
            subset = [r for r in self.data.values() if r['role']==role]
            keys[role] = {r['connectivity'] for r in subset}
            self.assertEqual((len(subset),len(keys[role])),(n,m))
            self.assertTrue(all((r['formula']=='C8H10')==(role=='test') for r in subset))
        self.assertFalse(keys['train'] & keys['test'])
        with self.assertRaises(ValueError):
            p.fit(list(self.data.values()),1,.1)

    def test_atom_order_invariance(self):
        self.assertEqual(p.features('Cc(c1)c(C)ccc1'),p.features('Cc1ccccc1C'))
        with self.assertRaises(ValueError):
            p.features('Oc1ccccc1')

    def test_xylenes(self):
        smiles = [self.data[a]['smiles'] for a,b in p.PAIRS[1:]]
        for depth,n in [(0,1),(1,3)]:
            self.assertEqual(len({frozenset(p.features(s,depth).items()) for s in smiles}),n)
        self.assertEqual(self.pred['atom_mix'][1],self.pred['atom_mix'][3])

    def test_solver(self):
        x,y = p.solve([[2.,1.],[1.,2.]],[1.,0.])
        self.assertAlmostEqual(x,2/3)
        self.assertAlmostEqual(y,-1/3)

    def test_tie_and_zero(self):
        self.assertEqual(p.winners([1.,1.-1e-12,.5]),[0,1])
        with self.assertRaises(ValueError):
            p.normalized({1:0})

    def test_spectra(self):
        self.assertIn(52.5,self.data['JP001537']['spectrum'])
        for spectra in self.pred.values():
            for v in spectra:
                self.assertAlmostEqual(p.dot(v,v),1)
                self.assertTrue(all(0 < k <= 108 and i>0 for k,i in v.items()))

    def test_no_test_intensity_in_fit(self):
        changed = {k:dict(r) for k,r in self.data.items()}
        for r in changed.values():
            if r['role']=='test':
                r['spectrum']={50:1.0}
        self.assertEqual(p.evaluate(changed)[2],self.pred)

    def test_rank(self):
        self.assertEqual(len(self.rows),48)
        self.assertEqual([m[2:] for m in self.metrics],
                         [[0,8,0],[0,7,1],[2,0,6],[2,0,6],[1,0,7],[3,0,5]])
        row=next(r for r in self.rows if r[:2]==['graph_mix','JP000209'])
        self.assertEqual(row[7],'邻二甲苯')
        self.assertAlmostEqual(row[8],-.0428809847)

    def test_diagnostic_keeps_records(self):
        a,b = p.channel_check(self.data)
        self.assertAlmostEqual(a,.2427892362)
        self.assertAlmostEqual(b,.9874776597)
        self.assertIn(90,self.data['JP001533']['spectrum'])
        self.assertNotIn(91,self.data['JP001533']['spectrum'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
