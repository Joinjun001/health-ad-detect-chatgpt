import unittest,sys,pathlib,tempfile
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"src"))
import collection,cli
class Collection(unittest.TestCase):
    def test_tsv(self):
        raw="level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n5\t1\t1\t1\t1\t1\t3\t5\t10\t7\t90\t건강\n5\t1\t1\t1\t1\t2\t15\t5\t9\t7\t80\t식품\n"
        self.assertEqual(collection.parse_tsv(raw),[{"text":"건강 식품","x":3,"y":5,"width":21,"height":7,"confidence":85.0}])
    def test_literal_quote(self):
        raw="level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n5\t1\t1\t1\t1\t1\t3\t5\t10\t7\t90\t\"\n5\t1\t1\t1\t2\t1\t3\t15\t10\t7\t80\t건강\n"
        self.assertEqual(len(collection.parse_tsv(raw)),2)
    def test_schema(self):
        old=cli.DB
        with tempfile.TemporaryDirectory() as d:
            try:
                cli.DB=pathlib.Path(d)/"x.db"
                with collection.db() as c:
                    pid=collection.page(c,"https://example.com","테스트","manual_capture","테스트")
                    self.assertEqual(pid,collection.page(c,"https://example.com","테스트","manual_capture","테스트"))
                    self.assertEqual(c.execute("SELECT count(*) FROM collected_pages").fetchone()[0],1)
            finally: cli.DB=old
