import unittest,sys,pathlib,tempfile
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"src"))
import sampling,cli
class Sampling(unittest.TestCase):
    def test_independent_review(self):
        old=cli.DB
        with tempfile.TemporaryDirectory() as d:
            try:
                cli.DB=pathlib.Path(d)/"db"
                with sampling.db() as c:
                    p=dict(source_url="https://example.com",source_kind="retail_excerpt",food_type_hint="unknown",claim_text="fixture",target_group="normal_candidate")
                    i=sampling.add(c,p)
                    self.assertEqual(i,sampling.add(c,p))
                    self.assertEqual(sampling.status(c)["confirmed"]["normal"],0)
                    r=dict(candidate_id=i,reviewer="a",label="normal",food_type="health_functional",claim_type="기능성",evidence="fixture")
                    sampling.review(c,r); self.assertEqual(sampling.status(c)["confirmed"]["normal"],0)
                    sampling.review(c,dict(r,reviewer="b")); self.assertEqual(sampling.status(c)["confirmed"]["normal"],1)
                    sampling.review(c,dict(r,reviewer="c",label="uncertain")); self.assertEqual(sampling.status(c)["confirmed"]["normal"],0)
            finally: cli.DB=old
