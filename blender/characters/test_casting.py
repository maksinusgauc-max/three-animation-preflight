import json
from pathlib import Path
import tempfile
import unittest
from .casting import cast, load_bank

BANK = Path(__file__).with_name("identities.json")
class CastingTest(unittest.TestCase):
    def setUp(self):self.bank=load_bank(BANK)
    def test_role_stability_and_distinctness(self):
        roles=["witness","guard","operator","resident"]
        a=cast(self.bank,roles,seed="scp")
        self.assertEqual(a,cast(self.bank,roles+["witness"],seed="scp"))
        self.assertEqual(a,cast(self.bank,list(reversed(roles)),seed="scp"))
        self.assertEqual(len(set(a.values())),len(roles))
    def test_lock_existing_cast_when_roles_added(self):
        a=cast(self.bank,["witness","guard"],seed="scp")
        b=cast(self.bank,["witness","guard","operator"],seed="scp",previous=a)
        self.assertEqual({k:b[k] for k in a},a)
        self.assertEqual(len(set(b.values())),3)
    def test_bad_assignments_fail(self):
        ids=list(self.bank)
        for kwargs in ({"explicit":{"guard":"missing"}},{"explicit":{"guard":ids[0],"witness":ids[0]}},{"previous":{"guard":ids[0],"witness":ids[0]}}):
            with self.assertRaises(ValueError):cast(self.bank,["guard","witness"],**kwargs)
        with self.assertRaises(ValueError):cast(self.bank,[f"r{i}" for i in range(len(self.bank)+1)])
    def test_duplicate_geometry_rejected(self):
        doc=json.loads(BANK.read_text());doc[1]["morphs"]=doc[0]["morphs"];doc[1]["height_m"]=doc[0]["height_m"]
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"test.json";p.write_text(json.dumps(doc))
            with self.assertRaises(ValueError):load_bank(p)
if __name__=="__main__":unittest.main()
