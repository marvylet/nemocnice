"""Testy pěti ukázkových situací ze zadání. Spuštění: python -m unittest -v"""
import os
import sys
import unittest
from itertools import islice

# složka projektu je o úroveň výš než tento soubor (tests/test_smeny.py)
SLOZKA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SLOZKA)          # aby šel najít smeny.py, ať testy spustíte odkudkoli

import smeny


def priprav(jmeno):
    """Načte konfiguraci ze složky assets/ a vytvoří z ní model."""
    cfg = smeny.nacti(os.path.join(smeny.ASSETS, jmeno))
    return cfg, smeny.Model(cfg)


def hledej(model):
    """Generátor řešení v jednom procesu, bez pauzy a zastavování."""
    return smeny.prohledej(model, [], lambda: None, True)


class TestUkazek(unittest.TestCase):
    def zkontroluj(self, cfg, reseni):
        """Každý rozpis musí mít všechny směny a neporušovat žádné pravidlo."""
        for rozpis in reseni:
            self.assertEqual(len(rozpis), cfg["dny"] * 2)
            self.assertEqual(smeny.poruseni(cfg, rozpis), [])

    def test_vo1_vsechna_reseni(self):
        cfg, model = priprav("vo1.json")
        reseni = list(hledej(model))
        self.assertEqual(len(reseni), 4)
        self.assertEqual(len({str(r) for r in reseni}), 4)      # žádné dvakrát
        self.zkontroluj(cfg, reseni)

    def test_vt2_pocet_reseni(self):
        cfg, model = priprav("vt2.json")
        self.zkontroluj(cfg, islice(hledej(model), 100))
        pocet = sum(1 for _ in hledej(model))                   # trvá desítky sekund
        self.assertEqual(pocet, 4066278)

    def test_vu3_deset_ruznych(self):
        cfg, model = priprav("vu3.json")
        reseni = list(islice(hledej(model), 10))
        self.assertEqual(len({str(r) for r in reseni}), 10)
        self.zkontroluj(cfg, reseni)

    def test_o4v_jeden_rozpis(self):
        cfg, model = priprav("o4v.json")
        reseni = list(islice(hledej(model), 1))
        self.assertEqual(len(reseni), 1)
        self.zkontroluj(cfg, reseni)

    def test_r5x_nelze_sestavit(self):
        # úplné prohledávání by trvalo dlouho, nemožnost odhalí kontrola kapacity
        _, model = priprav("r5x.json")
        chyby = model.proc_nelze()
        self.assertEqual(len(chyby), 1)
        self.assertIn("pá", chyby[0])

    def test_kontrola_odhali_chybu(self):
        # ověření, že poruseni() neschválí cokoli: Adam má v jeden den obě směny
        cfg, _ = priprav("vo1.json")
        spatny = [["Adam"], ["Adam"], ["Barbora"], ["Adam"]]
        self.assertNotEqual(smeny.poruseni(cfg, spatny), [])


if __name__ == "__main__":
    unittest.main()