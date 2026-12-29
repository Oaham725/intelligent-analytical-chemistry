"""Meaningful numerical/boundary tests. Run from package/code as documented."""
import importlib.util
from pathlib import Path
import unittest
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import ch10_extended as ext
path=Path(__file__).resolve().parents[1]/'ch10.py'
spec=importlib.util.spec_from_file_location('ch10',path)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class TestCh10(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.refs=m.load_references();cls.queries=m.build_teaching_queries(cls.refs)
    def test_identical_and_zero(self):
        self.assertAlmostEqual(m.cosine_sparse([(10,2),(20,3)],[(10,2),(20,3)])[0],1)
        self.assertEqual(m.cosine_sparse([],[(10,1)])[0],0)
        self.assertFalse(m.candidate_matrix(self.queries[6],self.refs)[0]['cosine_defined'])
        self.assertEqual(m.decide(self.queries[0],[])['status'],'reject_empty_library')
    def test_mz_tolerance_and_unmatched_norm(self):
        self.assertAlmostEqual(m.cosine_sparse([(91.2,1)],[(91,1)],.3)[0],1)
        self.assertEqual(m.cosine_sparse([(91.4,1)],[(91,1)],.3)[0],0)
        self.assertAlmostEqual(m.cosine_sparse([(91,1),(150,1)],[(91,1)])[0],2**-.5)
    def test_no_double_matching(self):
        score,pairs=m.cosine_sparse([(90.9,1),(91.1,1)],[(91,1)],.3)
        self.assertEqual(len(pairs),1);self.assertLessEqual(score,1)
    def test_competing_peaks_greedy_can_miss_maximum_cosine(self):
        query = [(100.00, 1), (100.25, 1)]
        reference = [(100.20, 1), (100.50, 1)]
        tolerance = 0.3
        score, pairs = m.cosine_sparse(query, reference, tolerance)
        self.assertEqual([(p['query_mz'], p['reference_mz']) for p in pairs],
                         [(100.25, 100.20)])
        self.assertAlmostEqual(pairs[0]['mass_error_da'], 0.05)
        self.assertGreater(abs(query[0][0] - reference[1][0]), tolerance)
        self.assertAlmostEqual(score, 0.5)

        # Pair in ascending m/z order instead. Both full-spectrum norms are sqrt(2).
        alternative = list(zip(query, reference))
        for (q, _), (r, _) in alternative:
            self.assertLessEqual(abs(q - r), tolerance)
        other_score = sum(qi * ri for (_, qi), (_, ri) in alternative) / 2
        self.assertAlmostEqual(other_score, 1.0)
        self.assertGreater(other_score, score)
    def test_invalid_intensity(self):
        with self.assertRaises(ValueError):m.clean_peaks([(91,-1)])
    def test_known_affine_drift_recovery(self):
        r=[2,4,6,8];o=[1.2*t+.5 for t in r];a,b=m.fit_rt_alignment(o,r)
        self.assertAlmostEqual(a,1/1.2);self.assertAlmostEqual(b,-.5/1.2)
        self.assertAlmostEqual(m.apply_rt(1.2*5+.5,a,b),5)
    def test_ri_formula_and_outside_bracket(self):
        self.assertAlmostEqual(m.linear_ri(9.12),878)
        with self.assertRaises(ValueError):m.linear_ri(10.5)
    def test_real_record_integrity(self):
        self.assertEqual([len(r['peaks']) for r in self.refs],[17,22,23,23])
    def test_deliberate_stress_ranking_change(self):
        r=m.decide(self.queries[1],self.refs)
        self.assertEqual(r['baseline_forced_top1'],'m-xylene')
        self.assertEqual(r['selected'],'p-xylene')
    def test_ambiguity_missing_and_conflict(self):
        self.assertEqual(m.decide(self.queries[2],self.refs)['status'],'ambiguous')
        self.assertEqual(m.decide(self.queries[3],self.refs)['status'],'candidate_only_missing_ri')
        self.assertEqual(m.decide(self.queries[4],self.refs)['status'],'reject_ri_conflict')
        missing_ref=[dict(r,ri=None if r['id']=='m-xylene' else r['ri']) for r in self.refs]
        self.assertEqual(m.decide(self.queries[2],missing_ref)['status'],'candidate_only_missing_ri')
    def test_outside_library_and_zero(self):
        self.assertEqual(m.decide(self.queries[5],self.refs)['status'],'reject_low_similarity')
        self.assertEqual(m.decide(self.queries[6],self.refs)['status'],'reject_no_signal')
    def test_simulated_checkpoint_improvement(self):
        r=m.rt_case();self.assertLess(r['check_rmse_after_min'],r['check_rmse_before_min']/50)


class TestExtendedCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.refs=ext.load_extended_references()
    def test_extended_sources_are_70ev_and_have_expected_peaks(self):
        self.assertEqual(len(self.refs),7)
        self.assertEqual([len(r['peaks']) for r in self.refs[-3:]],[17,20,29])
        for source in ext.manifest():
            p=ext.base.parse_massbank(ext.DATA/'raw'/(source['accession']+'.txt'))
            self.assertIn('IONIZATION_ENERGY 70 eV',p['metadata']['AC$MASS_SPECTROMETRY'])
            self.assertEqual(source['license'],'CC BY-NC-SA')
    def test_exclusion_is_by_compound_not_record(self):
        copy=dict(self.refs[2],accession='extra_same_compound_record')
        lib=ext.exclude_compound(self.refs+[copy],'m-xylene')
        self.assertEqual(len(lib),6)
        self.assertFalse(any(r['id']=='m-xylene' for r in lib))
    def test_queries_are_reproducible_and_deletions_nested(self):
        r=self.refs[2]
        a=ext.make_query(r,.15,.1,3);b=ext.make_query(r,.15,.1,3)
        self.assertEqual(a,b)
        smaller=ext.make_query(r,.15,.5,3)
        self.assertTrue(set(x for x,y in smaller['peaks']).issubset(set(x for x,y in a['peaks'])))
        lower_noise=ext.make_query(r,.05,.1,3)
        self.assertEqual([x for x,y in a['peaks']],[x for x,y in lower_noise['peaks']])
    def test_leave_one_out_keeps_similarity_failure_visible(self):
        r=self.refs[2];q=ext.make_query(r)
        result=ext.compact_result(q,ext.exclude_compound(self.refs,r['id']),'open_set')
        self.assertFalse(result['source_present_in_library'])
        self.assertGreater(result['top_cosine'],.99)
        self.assertEqual(result['outcome'],'false_accept_outside_library')
    def test_orthogonal_ri_can_reject_toluene_lookalike(self):
        r=next(r for r in self.refs if r['id']=='toluene');q=ext.make_query(r)
        out=ext.compact_result(q,ext.exclude_compound(self.refs,'toluene'),'open_set')
        self.assertGreater(out['top_cosine'],.8)
        self.assertEqual(out['status'],'reject_ri_conflict')
    def test_sensitivity_rules_do_not_mutate_defaults(self):
        before=dict(ext.base.RULES);q=ext.make_query(self.refs[2],.15,.1,1)
        ext.base.decide(q,self.refs,dict(ext.base.RULES,minimum_cosine=.95,ri_window=10))
        self.assertEqual(ext.base.RULES,before)
    def test_mixture_conditioning_numerical_example(self):
        result=ext.isomer_mixture_conditioning(self.refs)
        self.assertAlmostEqual(result['normalized_column_inner_product'],.9978639271788788)
        self.assertAlmostEqual(result['two_column_condition_number'],30.5826366994064)
        self.assertAlmostEqual(result['relative_spectral_difference_percent'],1.9618975495714261)
    def test_deleting_all_peaks_rejects_no_signal(self):
        q=ext.make_query(self.refs[0],.15,1.,0)
        result=ext.base.decide(q,self.refs)
        self.assertEqual(result['status'],'reject_no_signal')
        self.assertTrue(all(not r['cosine_defined'] for r in result['evidence']))

if __name__=='__main__': unittest.main(verbosity=2)
