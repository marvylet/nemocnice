# Plánování služeb lékařů

**Školní projekt**

| Údaj | Hodnota |
|---|---|
| Název projektu | Plánování služeb lékařů |
| Autor | Marek Sedláček |
| Kontaktní údaje | marvylet6@gmail.com |
| Datum vypracování | 27.12.2026 - 31.12.2026 |
| Název školy | SPŠE Ječná |
| Třída | C4a |
| Charakter práce | školní projekt |

## 1. Specifikace požadavků

Konzolová aplikace hledá rozpisy denních a nočních služeb lékařů podle zadaných pravidel. Používá jen standardní knihovnu Pythonu.

| ID | Požadavek |
|---|---|
| F1 | Zadání lékařů a pravidel před výpočtem |
| F2 | Režimy: všechna řešení, LIMIT N, TIMEOUT X |
| F3 | Spuštění až na pokyn, pauza, resume, restart, okamžité ukončení |
| F4 | Zobrazení stavu výpočtu a jednotlivých procesů |
| F5 | Srozumitelné zobrazení výsledků |
| F6 | Záznam průběhu analyzovatelný i po pádu |
| F7 | Funkce navíc: proč rozpis nejde, ověření výsledků |
| N1 | Paralelní výpočet bez duplicitní práce a zasekávání |

## 2. Architektura

Celá aplikace je v souboru `../smeny.py`, rozděleném na bloky s vlastní odpovědností.

```
projekt/
├── smeny.py          aplikace
├── assets/           konfigurace (*.json)
├── tests/            unit testy
├── behy/             vzniká za běhu: logy a výsledky
└── DOKUMENTACE.md
```

### 2.1 Komponenty

```mermaid
flowchart TB
    subgraph hlavni[Hlavní proces]
        M[Menu: main]
        K[Konfigurace: nacti]
        V[Řízení: Vypocet]
        H[Vlákno hlidac]
        O[Výstupy a ověření]
    end
    subgraph delnici[Pracovní procesy P0 až Pn]
        P[pracovnik]
        S[prohledej: backtracking]
        R[Model: pravidla]
    end
    A[(assets/*.json)] --> K
    M --> K
    M --> V
    M --> O
    V --> H
    V -- fronta úkolů, události --> P
    P -- sdílená pole --> V
    P --> S --> R
    P --> B[(behy/: logy, výsledky)]
    O --> B
```

Hlavní proces naplní frontu úkoly (různé začátky rozpisu, takže se nic nepočítá dvakrát) a pracovní procesy si je berou. Každý prohledává svůj podstrom backtrackingem. Procesy místo vláken proto, že v běžném CPythonu brání zámek GIL paralelnímu výpočtu ve vláknech.

### 2.2 Synchronizační primitiva

| Primitivum | Účel | Zdůvodnění |
|---|---|---|
| `mp.Queue` | rozdávání úkolů, `None` = konec | každý úkol dostane právě jeden proces |
| `mp.Event` `bezi` | pauza a resume | pasivní čekání bez zatížení CPU |
| `mp.Event` `stop` | konec, restart, timeout, limit | jeden signál pro všechny procesy |
| `mp.Value` se zámkem | počítadlo v režimu LIMIT | kontrola a přičtení musí být atomické |
| `mp.Array` bez zámku | stav a statistiky | do každého prvku zapisuje jen jeden proces |
| `threading.Thread` | hlídač času a konce | menu zůstává volné pro uživatele |

## 3. Běh aplikace

### 3.1 Stavy výpočtu

```mermaid
stateDiagram-v2
    [*] --> Nespusteno
    Nespusteno --> Bezi : 3 spustit
    Bezi --> Pozastaveno : 5 pauza
    Pozastaveno --> Bezi : 6 resume
    Bezi --> Skoncil : prohledáno vše / limit / timeout / havárie
    Bezi --> Bezi : 7 restart
    Pozastaveno --> Bezi : 7 restart
    Skoncil --> Bezi : 3 nebo 7
    Nespusteno --> [*] : 0
    Bezi --> [*] : 0
    Pozastaveno --> [*] : 0
    Skoncil --> [*] : 0
```

### 3.2 Spuštění, pauza a ukončení

```mermaid
sequenceDiagram
    actor U as Uživatel
    participant M as Menu
    participant V as Vypocet
    participant Q as Fronta
    participant P as Pracovní proces
    U->>M: 1 načíst konfiguraci
    U->>M: 3 spustit
    M->>V: Vypocet(cfg)
    V->>Q: vloží úkoly a zarážky None
    V->>P: start()
    loop dokud jsou úkoly
        P->>Q: get()
        Q-->>P: začátek rozpisu
        P->>P: prohledej(), zápis řešení a logu
    end
    U->>M: 5 pauza
    M->>P: bezi.clear()
    P->>P: čeká v bezi.wait()
    U->>M: 6 resume
    M->>P: bezi.set()
    U->>M: 0 konec
    M->>V: ukonci()
    V->>P: stop.set(), bezi.set()
    P-->>V: proces skončí
```

## 4. Rozhraní, protokoly a závislosti

- **Rozhraní:** textová konzole s číselným menu.
- **Prostředí:** Python 3.10 nebo novější, testováno na 3.13.18.
- **Závislosti:** žádné knihovny třetích stran ani externí služby. Ze standardní knihovny `multiprocessing`, `threading`, `itertools`, `json`, `csv`, `os`, `glob`, `signal`, `time`, v testech `unittest` a `sys`.
- **Databáze a síťová komunikace:** aplikace je nepoužívá.
- **Mezi procesy:** fronta předává dvojice `(číslo úkolu, začátek rozpisu)`, `None` znamená konec.

## 5. Právní a licenční aspekty

- **Autorská práva:** jde o školní dílo.
- **Použití nástrojů AI:** kód a dokumentace byly vytvořeny s asistencí AI asistenta Claude.
- **Závislosti:** pouze Python a jeho standardní knihovna (licence Python Software Foundation).
- **Osobní údaje:** ukázková data jsou smyšlená. Při zadání skutečných lékařů jde o osobní údaje; ty se ukládají i do `behy/` a je třeba je chránit podle GDPR.
- **Omezení použití:** pravidla jsou modelová. Aplikace nezaručuje soulad se zdravotnickými ani pracovněprávními předpisy.

## 6. Konfigurace

Konfigurace je soubor JSON v UTF-8 ve složce `../assets`. Neznámý klíč se hlásí jako chyba.

### 6.1 Hlavní klíče

| Klíč | Povinný | Hodnoty | Výchozí | Význam |
|---|---|---|---|---|
| `dny` | ano | celé číslo ≥ 1 | | délka období, den 1 je pondělí |
| `lekari` | ano | objekt jméno → vlastnosti | | seznam lékařů |
| `obsazeni` | ano | seznam `{kdy, pocet}` | | počet lékařů na směně; pozdější pravidlo přepíše dřívější, bez pravidla 0 |
| `vyzaduje` | ne | seznam `{kdy, kvalifikace, min}` | `[]` | minimální počet lékařů s kvalifikací (`kdy` nepovinné) |
| `zakazane_dvojice` | ne | seznam `{kdy, kdo: [A, B]}` | `[]` | nesmějí sloužit spolu (`kdy` nepovinné) |
| `jen_s` | ne | seznam `{kdo, s: [..]}` | `[]` | `kdo` smí sloužit jen s někým ze `s` |
| `pevne` | ne | seznam `{kdy, kdo}` | `[]` | lékař v dané směně musí být |
| `max_smen_denne` | ne | 1 nebo 2 | 1 | nejvýše směn za den |
| `po_nocni_ne_denni` | ne | true / false | false | zákaz denní po noční |
| `rezim` | ne | `vse`, `limit`, `timeout` | `vse` | režim hledání |
| `limit` | ne | celé číslo ≥ 1 | 1 | N pro režim limit |
| `timeout` | ne | sekundy > 0 | 60 | X pro režim timeout (bez času pauzy) |
| `procesy` | ne | celé číslo ≥ 0 | 0 | počet procesů, 0 = podle CPU |
| `max_ulozit` | ne | celé číslo ≥ 0 | 10000 | nejvýše uložených řešení na proces |

### 6.2 Vlastnosti lékaře (všechny nepovinné)

| Klíč | Hodnoty | Význam |
|---|---|---|
| `kvalifikace` | seznam textů | atestace |
| `nemuze` | seznam vzorů | kdy lékař nemůže |
| `limity` | seznam `{min, max, za, smeny}` | `za`: `tyden` nebo `obdobi` (povinné); `min`, `max`: počty; `smeny`: `D`, `N`, `*` |
| `max_dni_za_sebou` | celé číslo | nejvýše pracovních dní v řadě |
| `max_noci_za_sebou` | celé číslo | nejvýše nočních v řadě |
| `preferuje` | `D` nebo `N` | nezávazná preference, mění jen pořadí hledání v režimech limit a timeout |

### 6.3 Vzor `kdy`

`dny[:směna]`, kde dny oddělené čárkou jsou `*`, `po út st čt pá so ne`, `vsedni`, `vikend`, číslo dne (`5`) nebo rozsah (`8-14`). Směna je `D`, `N` nebo `*`. Příklady: `"po,st"`, `"vsedni:D"`, `"1-14:N"`.

### 6.4 Příklad

```json
{
  "dny": 7,
  "lekari": {
    "Adam": {"kvalifikace": ["chirurgie"]},
    "Barbora": {"nemuze": ["vikend"]},
    "Cyril": {"limity": [{"max": 3, "za": "tyden"}]}
  },
  "obsazeni": [{"kdy": "*", "pocet": 1}],
  "po_nocni_ne_denni": true,
  "rezim": "limit",
  "limit": 10
}
```

## 7. Instalace, spuštění a použití

1. Nainstalujte Python 3.10 nebo novější.
2. Zkopírujte složku projektu. Nic dalšího se neinstaluje.
3. Ve složce projektu spusťte `python smeny.py`.

Obvyklý postup: **1** načíst → **2** režim a procesy → **3** spustit → **4** stav → **8** výsledky → **0** konec.

| Volba | Funkce |
|---|---|
| 1 | načte konfiguraci (číslo ze seznamu nebo cesta k souboru) |
| 2 | nastaví režim, N nebo sekundy a počet procesů |
| 3 | spustí hledání |
| 4 | stav výpočtu a každého procesu |
| 5 / 6 | pauza / pokračování |
| 7 | restart od začátku; soubor se načte znovu, nastavení z volby 2 zůstává |
| 8 | zobrazí zvolený rozpis, počty služeb, kontrolu a nabídne export do CSV |
| 9 | uvolňuje pravidla po jednom a ukáže, které umožní rozpis sestavit |
| 10 | porovná backtracking s hrubou silou (jen malá zadání) |
| 11 | rozbor logů z posledních 10 běhů |
| 0 | ukončí aplikaci i všechny procesy |

**Změna požadavků během výpočtu:** upravte a uložte JSON, zvolte 7.

**Dvě instance najednou** lze spustit, každý běh má vlastní složku v `behy/`.

## 8. Import a export dat

| Soubor | Směr | Formát |
|---|---|---|
| `assets/*.json` | import | JSON podle kapitoly 6 |
| `behy/<běh>/konfigurace.json` | export | použitá konfigurace včetně výchozích hodnot |
| `behy/<běh>/vysledky_<n>.jsonl` | export | jeden rozpis na řádek: seznam směn (1D, 1N, 2D, 2N, …), směna je seznam jmen |
| `behy/<běh>/rozpis_<číslo>.csv` | export | oddělovač `;`, UTF-8 s BOM, sloupce Den, Denní, Noční |
| `behy/<běh>/log_<n>.txt` | export | řádky `HH:MM:SS UDÁLOST` |

Události v logu: `START`, `BERU`, `PRŮBĚH` (po 5 s), `HOTOVO`, `PAUZA`, `POKRAČUJI`, `PŘERUŠENO`, `CHYBA`, `KONEC`. Po každém záznamu se volá `fsync`, aby přežil pád.

## 9. Chybové stavy

Číselné kódy aplikace nemá. Vypíše `CHYBA: popis` a vrátí se do menu.

| Projev | Řešení |
|---|---|
| neznámý klíč, lékař, den nebo směna; `Expecting …`; název chybějícího klíče | opravit JSON podle kapitoly 6 |
| `No such file or directory` | vybrat soubor číslem ze seznamu |
| `Rozpis nelze sestavit` nebo 0 řešení při úplném prohledání | volba 9, upravit pravidla |
| proces ve stavu `HAVÁRIE` | výsledek není úplný, restart (7) |
| restart počítače během výpočtu | volba 11 ukáže nedokončené úkoly, spustit znovu |

## 10. Testování a validace

`python -m unittest -v` (Linux, Python 3.13.18): **6 testů, všechny prošly.** Ověřují:
- VO1: právě 4 rozpisy
- VT2: 4 066 278 řešení
- VU3: 10 různých rozpisů
- O4V: nalezení rozpisu na 4 týdny
- R5X: rozpoznání nedostatku lékařů
- odmítnutí záměrně chybného rozpisu

**Ručně (Linux):** pauza, resume, restart, timeout, ukončení, zabití procesu, chybné vstupy a export do CSV se chovaly podle očekávání.

**Validace:** každý zobrazený rozpis kontroluje funkce `poruseni`; u VO1 se výsledek shoduje s hrubou silou.

**Netestováno:** macOS; unit testy nepokrývají paralelní běh a menu.

**Zhodnocení:** požadavky F1 až F7 a N1 jsou splněny s omezeními z kapitoly 11.

## 11. Verze a známé problémy

### 11.1 Přehled verzí

| Verze | Změny |
|---|---|
| 1.0 | první funkční aplikace |
| 1.1 | menu přepsáno na `match/case` |
| 1.2 | přidány unit testy |
| 1.3 | konfigurace přesunuty do `../assets` |

### 11.2 Známé chyby a omezení

- Zadání `0` při výběru souboru (volba 1) nebo běhu (volba 11) vybere poslední položku.
- Hodnota `rezim` a datové typy v JSON se při načtení nekontrolují. Neznámý režim hledá všechna řešení.
- Den mimo plánované období ve vzoru `kdy` se tiše ignoruje.
- Volba 9 i u řešitelného zadání vypisuje u pravidel `POMŮŽE`.
- Volba 8 načítá všechna uložená řešení do paměti.
- Násilné zabití procesu přesně při čtení z fronty může zablokovat ostatní procesy. Volba 0 aplikaci ukončí.
- Po pádu aplikace nebo systému se výpočet spouští od začátku.
- Preference nezaručují nejlepší možný rozpis.
