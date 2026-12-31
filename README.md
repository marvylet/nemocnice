# Plánování služeb lékařů

Spuštění: `python smeny.py` (Python 3.10+, jen standardní knihovna). Konfigurace `*.json` dejte do složky `assets/` vedle `smeny.py`.

```
projekt/
├── smeny.py          aplikace
├── assets/           konfigurace: vo1, vt2, vu3, o4v, r5x (.json)
├── tests/            __init__.py, test_smeny.py
├── behy/             vzniká za běhu: logy a výsledky
├── README.md         tento návod
└── DOKUMENTACE.md
```

## Postup
1 (načíst) → 2 (režim, procesy) → 3 (spustit) → 4 (stav) / 5 (pauza) / 6 (resume) → 8 (výsledky) → 0 (konec).

Ve volbě 1 vyberte číslo souboru ze složky `assets/`, nebo zadejte cestu k jinému.

**Změna požadavků během výpočtu:** upravte a uložte JSON, zvolte **7**. Restart soubor načte znovu; režim, limit, timeout a počet procesů zůstanou z volby 2.

Po skončení výpočtu program vypíše důvod. Jen „výsledek je úplný“ znamená, že je prohledáno všechno (0 řešení = rozpis neexistuje).

## Jak přepsat slovní zadání do JSON
Povinné jsou `dny`, `lekari`, `obsazeni`. Den 1 je pondělí.

**Vzor `kdy`:** `"*"`, `"po,st"`, `"vsedni"`, `"vikend"`, `"8-14"` (čísla dnů), za dvojtečkou směna: `"vsedni:D"`, `"*:N"`.

| Věta v zadání | Zápis |
|---|---|
| na směně jeden lékař | `"obsazeni": [{"kdy": "*", "pocet": 1}]` (pozdější řádek přepíše dřívější) |
| alespoň jeden má atestaci | `"vyzaduje": [{"kvalifikace": "chirurgie", "min": 1}]` |
| A a B nesmí spolu | `"zakazane_dvojice": [{"kdo": ["A","B"]}]` (lze přidat `"kdy"`) |
| D smí jen s A nebo G | `"jen_s": [{"kdo": "D", "s": ["A","G"]}]` |
| A musí sloužit v pondělí v noci | `"pevne": [{"kdy": "po:N", "kdo": "A"}]` |
| nemůže v pondělí a o víkendu v noci | u lékaře `"nemuze": ["po", "vikend:N"]` |
| nejvýše 3 služby týdně | u lékaře `"limity": [{"max": 3, "za": "tyden"}]` |
| alespoň 1 denní týdně | `"limity": [{"min": 1, "za": "tyden", "smeny": "D"}]` |
| nejvýše 8 za celé období | `"limity": [{"max": 8, "za": "obdobi"}]` |
| nejvýše 3 dny / 1 noc za sebou | `"max_dni_za_sebou": 3`, `"max_noci_za_sebou": 1` |
| preferuje noční (nezávazné) | `"preferuje": "N"` |
| po noční nesmí denní | `"po_nocni_ne_denni": true` |
| dvě služby denně povoleny | `"max_smen_denne": 2` (výchozí 1) |

Preference mění jen pořadí prohledávání (v režimech limit a timeout), nezaručují nejlepší rozpis.

## Jak to funguje (k obhajobě)
- **Menu** (`main`): volby rozlišuje `match/case`; delší akce jsou ve funkcích `vyber_soubor`, `nastav_rezim` a `spust`.
- **Backtracking** (`prohledej`): obsazuje směny po jedné; když tým poruší pravidlo (`muze`), větev se hned zahodí.
- **Rozdělení práce** (`rozdel_praci`): první směny se rozvinou na různé začátky rozpisu. Začátky se liší, takže se žádná práce nedělá dvakrát. Úkolů je zhruba 50× víc než procesů, kdo skončí, bere další.
- **Procesy, ne vlákna:** kvůli zámku GIL by vlákna v běžném CPythonu nepočítala paralelně.

| Primitivum | K čemu | Proč |
|---|---|---|
| `Queue` | fronta úkolů, `None` = konec | každý úkol dostane právě jeden proces |
| `Event bezi` | pauza a resume | `wait()` čeká bez zatěžování CPU |
| `Event stop` | konec, restart, timeout, limit | jeden signál pro všechny |
| `Value` + zámek | počítadlo v režimu LIMIT | kontrola a přičtení musí být atomické, jinak vznikne víc než N řešení |
| `Array` bez zámku | stav a statistiky | do každého prvku zapisuje jen jeden proces |
| `Thread hlidac` | čas, timeout, konec výpočtu | menu je mezitím volné pro uživatele |

- **Zaseknutí:** procesy nikdy nedrží dva zámky najednou. Před ukončením se pozastavené probudí; kdo neskončí do 1 s, je ukončen natvrdo.
- **Logy:** každý proces má vlastní soubor, `fsync` po každém záznamu. Volba 11 ukáže nedokončené úkoly.
- **Dva programy najednou:** každý běh má vlastní složku v `behy/`.

## Funkce navíc
- **9 Proč to nejde?** Uvolňuje pravidla po jednom a ukáže, které by pomohlo.
- **10 Ověřit úplnost:** porovná backtracking s hrubou silou (VO1).
- Nezávislá kontrola každého zobrazeného rozpisu, export do CSV, etická varování.

## Testy
`python -m unittest -v` (ve složce projektu). Testy jsou v `tests/` a konfigurace berou z `assets/`. Prázdný `tests/__init__.py` je potřeba, aby je tento krátký příkaz našel; bez něj použijte `python -m unittest discover -s tests -v`.

 Testuje pět ukázek ze zadání a to, že kontrola rozpisu pozná chybu. Test VT2 počítá všechna řešení, proto trvá nejdéle. Testy nezkoušejí paralelní běh ani ovládání z menu. Když změníte ukázkový JSON, upravte i očekávaný výsledek.

## Omezení
- Zadání `0` při výběru souboru (volba 1) nebo běhu (volba 11) vybere poslední položku.
- Ukládá se nejvýše `max_ulozit` (10 000) řešení na proces, počítají se všechna.
- Po pádu nebo restartu systému se ve výpočtu nepokračuje, spouští se znovu.
- Násilné zabití procesu přesně ve chvíli, kdy bere úkol z fronty, může zablokovat ostatní. Volba 0 aplikaci i tak ukončí.
- Ověření (volba 10) používá stejnou přípravu týmů jako výpočet, takže neodhalí chybu v pravidlech jedné směny.
