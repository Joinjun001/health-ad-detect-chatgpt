import unittest, tempfile, pathlib, sys, itertools, importlib.util, json, csv, subprocess, os
ROOT=pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
import cli,engine,rules,prompts
class Pipeline(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.old=cli.DB; cli.DB=pathlib.Path(self.temp.name)/"test.db"
        self.c=cli.connect()
    def tearDown(self):
        self.c.close(); cli.DB=self.old; self.temp.cleanup()
    def test_rule_parity(self):
        spec=importlib.util.spec_from_file_location("ref",ROOT/".reference/src/rules.py"); ref=importlib.util.module_from_spec(spec); spec.loader.exec_module(ref)
        for f,k,m in itertools.product((*engine.TYPES,"unknown"),engine.CLAIMS,(True,False,None)):
            self.assertEqual(engine.evaluate(f,k,m)[:2],ref.judge(f,k,m))
    def test_exact_copies(self):
        for n in ("rules.py","prompts.py","score.py"): self.assertEqual((ROOT/"src"/n).read_bytes(),(ROOT/".reference/src"/n).read_bytes())
    def test_four(self):
        e=engine.evaluate
        self.assertEqual(e("unknown","기능성",True,"four")[0],"UNDETERMINED")
        self.assertEqual(e("건강기능식품","기능성",None,"four",evidence_ready=True)[0],"REQUIREMENT_CHECK")
        self.assertEqual(e("건강기능식품","기능성",True,"four",evidence_ready=True)[0],"WITHIN_APPROVED_SCOPE")
        self.assertEqual(e("정제캡슐형일반식품","기능성",False,"four",evidence_ready=True)[0],"VIOLATION_CANDIDATE")
    def test_end_to_end(self):
        c=self.c; cli.seed(c)
        for method in ("A","B","C"):
            a=cli.dispatch(c,"get_pending_ads",{"method":method,"limit":1})[0]
            self.assertEqual(set(a),{"ad_id","prompt"}); self.assertNotIn("gold",json.dumps(a))
            d={"claim":"기능성","matches_recognized":False} if method=="C" else {"verdict":"위반","ho":3}
            p={"ad_id":a["ad_id"],"method":method,"run_id":"test-"+method,"model":"TEST_FIXTURE","model_output":d}
            r=cli.dispatch(c,"evaluate_ad_claim" if method=="C" else "record_direct_result",p)
            self.assertEqual(len(cli.dispatch(c,"get_analysis_result",{"run_id":r["run_id"]})),1)
            self.assertNotEqual(cli.dispatch(c,"get_pending_ads",{"method":method,"run_id":r["run_id"],"limit":1})[0]["ad_id"],a["ad_id"])
        self.assertEqual(cli.dispatch(c,"lookup_product",{"name":"존재하지않음"})["status"],"NOT_FOUND")
    def test_collected(self):
        a=cli.dispatch(self.c,"save_ad",{"product_name":"테스트","sentence":"건강에 도움"})
        r=cli.dispatch(self.c,"evaluate_ad_claim",{"ad_id":a["ad_id"],"model":"TEST_FIXTURE","mode":"four","model_output":{"claim":"기능성","matches_recognized":True}})
        self.assertEqual(r["verdict"],"UNDETERMINED")
    def test_input_validation(self):
        with self.assertRaises(ValueError): engine.evaluate("건강기능식품","기능성","true")
    def test_cli(self):
        env=dict(os.environ,HEALTH_AD_DB=str(cli.DB)); proc=subprocess.run([sys.executable,str(ROOT/"src/cli.py"),"status","--json","{}"],env=env,capture_output=True,text=True)
        self.assertEqual(proc.returncode,0,proc.stderr); self.assertTrue(json.loads(proc.stdout)["ok"])
if __name__=="__main__": unittest.main()
