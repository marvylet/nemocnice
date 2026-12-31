"""Plánování služeb lékařů - paralelní prohledávání. Spuštění: python smeny.py"""
import csv
import glob
import json
import multiprocessing as mp
import os
import signal
import threading
import time
from itertools import combinations, product

DNY = ["po", "út", "st", "čt", "pá", "so", "ne"]
CEKA, POCITA, PAUZA, HOTOV = 0, 1, 2, 3
STAVY = ["čeká", "počítá", "pauza", "skončil"]
# konfigurace leží ve složce assets/ vedle smeny.py, ať program spustíte odkudkoli
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


# ---------------------------------------------------------------- konfigurace
def sedi(kdy, den, smena):
    """Odpovídá den (od 0) a směna ('D'/'N') vzoru, např. 'po,st', 'vikend:N', '8-14'?"""
    dny, _, smeny = kdy.partition(":")
    if smeny not in ("", "*", smena):
        return False
    nazev = DNY[den % 7]
    for cast in dny.split(","):
        if cast in ("*", nazev):
            return True
        if (cast == "vsedni" and den % 7 < 5) or (cast == "vikend" and den % 7 >= 5):
            return True
        if cast[0].isdigit():                      # číslo dne nebo rozsah, číslováno od 1
            od, _, do = cast.partition("-")
            if int(od) <= den + 1 <= int(do or od):
                return True
    return False


def zkontroluj_vzor(kdy):
    dny, _, smeny = kdy.partition(":")
    if smeny not in ("", "*", "D", "N"):
        raise ValueError(f"neznámá směna ve vzoru '{kdy}'")
    for cast in dny.split(","):
        if cast not in DNY + ["*", "vsedni", "vikend"]:
            od, _, do = cast.partition("-")
            if not (od.isdigit() and (do or od).isdigit()):
                raise ValueError(f"neznámý den '{cast}' ve vzoru '{kdy}'")


def zkontroluj_klice(slovnik, povolene, kde):
    """Překlep v klíči by jinak pravidlo potichu vypnul."""
    navic = set(slovnik) - set(povolene.split())
    if navic:
        raise ValueError(f"neznámý klíč {navic} v části '{kde}'")


def nacti(soubor):
    with open(soubor, encoding="utf-8-sig") as f:
        cfg = json.load(f)
    zkontroluj_klice(cfg, "dny lekari obsazeni vyzaduje zakazane_dvojice jen_s pevne "
                     "max_smen_denne po_nocni_ne_denni rezim limit timeout procesy max_ulozit",
                     "hlavní")
    vychozi = {"vyzaduje": [], "zakazane_dvojice": [], "jen_s": [], "pevne": [],
               "max_smen_denne": 1, "po_nocni_ne_denni": False, "rezim": "vse",
               "limit": 1, "timeout": 60, "procesy": 0, "max_ulozit": 10000}
    cfg = {**vychozi, **cfg}
    jmena = set(cfg["lekari"])
    for jmeno, lekar in cfg["lekari"].items():
        zkontroluj_klice(lekar, "kvalifikace nemuze limity max_dni_za_sebou "
                         "max_noci_za_sebou preferuje", jmeno)
        for vzor in lekar.get("nemuze", []):
            zkontroluj_vzor(vzor)
        for lim in lekar.get("limity", []):
            zkontroluj_klice(lim, "min max za smeny", jmeno + " limity")
            if lim.get("za") not in ("tyden", "obdobi"):
                raise ValueError(f"{jmeno}: 'za' musí být tyden nebo obdobi")
            if lim.get("min", 0) > lim.get("max", 10**6):
                raise ValueError(f"{jmeno}: min je větší než max")
    pouzita = []
    for cast, klice in (("obsazeni", "kdy pocet"), ("vyzaduje", "kdy kvalifikace min"),
                        ("zakazane_dvojice", "kdy kdo"), ("jen_s", "kdo s"), ("pevne", "kdy kdo")):
        for p in cfg[cast]:
            zkontroluj_klice(p, klice, cast)
            zkontroluj_vzor(p.get("kdy", "*"))
            if "kdo" in p:
                pouzita += p["kdo"] if isinstance(p["kdo"], list) else [p["kdo"]]
            pouzita += p.get("s", [])
    if set(pouzita) - jmena:
        raise ValueError(f"neznámý lékař: {set(pouzita) - jmena}")
    return cfg


def eticka_varovani(cfg):
    if cfg["max_smen_denne"] > 1:
        print("VAROVÁNÍ: povoleny 2 směny denně, tedy 24 hodin služby.")
    if not cfg["po_nocni_ne_denni"]:
        print("VAROVÁNÍ: po noční smí následovat denní, tedy 24 hodin v kuse.")


# ---------------------------------------------------------------- model
class Model:
    """Předpočítá pro každou směnu (slot) všechny týmy, které vyhovují pravidlům jedné směny."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.sloty = cfg["dny"] * 2                # slot 0 = 1. den D, slot 1 = 1. den N, ...
        self.tymy, self.dostupni = [], []
        for i in range(self.sloty):
            den, smena = i // 2, "DN"[i % 2]
            volni = [j for j, l in cfg["lekari"].items()
                     if not any(sedi(v, den, smena) for v in l.get("nemuze", []))]
            pocet = 0
            for p in cfg["obsazeni"]:              # pozdější pravidlo přepíše dřívější
                if sedi(p["kdy"], den, smena):
                    pocet = p["pocet"]
            tymy = [t for t in combinations(volni, pocet) if self.tym_ok(t, den, smena)]
            self.tymy.append(tymy)
            self.dostupni.append({j for t in tymy for j in t})

    def tym_ok(self, tym, den, smena):
        cfg = self.cfg
        for p in cfg["vyzaduje"]:
            ma = sum(p["kvalifikace"] in cfg["lekari"][j].get("kvalifikace", []) for j in tym)
            if sedi(p.get("kdy", "*"), den, smena) and ma < p["min"]:
                return False
        for p in cfg["zakazane_dvojice"]:
            if sedi(p.get("kdy", "*"), den, smena) and set(p["kdo"]) <= set(tym):
                return False
        for p in cfg["jen_s"]:
            if p["kdo"] in tym and not set(p["s"]) & set(tym):
                return False
        return all(p["kdo"] in tym for p in cfg["pevne"] if sedi(p["kdy"], den, smena))

    def proc_nelze(self):
        """Rychlá kontrola kapacity: odhalí zjevně neřešitelné zadání bez prohledávání."""
        chyby = []
        for d in range(self.cfg["dny"]):
            popis = f"den {d + 1} ({DNY[d % 7]})"
            for i in (2 * d, 2 * d + 1):
                if not self.tymy[i]:
                    chyby.append(f"{popis} {'DN'[i % 2]}: nelze sestavit žádný vyhovující tým")
            if self.tymy[2 * d] and self.tymy[2 * d + 1]:
                potreba = len(self.tymy[2 * d][0]) + len(self.tymy[2 * d + 1][0])
                lidi = self.dostupni[2 * d] | self.dostupni[2 * d + 1]
                if len(lidi) * self.cfg["max_smen_denne"] < potreba:
                    chyby.append(f"{popis}: potřeba {potreba} služeb, dostupní jen {sorted(lidi)}")
        return chyby

    def muze(self, rozpis, tym):
        """Lze k částečnému rozpisu přidat tento tým? Kontroluje pravidla přes více směn."""
        cfg, i = self.cfg, len(rozpis)
        den, smena = i // 2, "DN"[i % 2]
        for j in tym:
            lekar = cfg["lekari"][j]
            if smena == "N" and cfg["max_smen_denne"] == 1 and j in rozpis[i - 1]:
                return False
            if smena == "D" and cfg["po_nocni_ne_denni"] and i > 0 and j in rozpis[i - 1]:
                return False
            moje = [s for s, t in enumerate(rozpis) if j in t]
            if "max_dni_za_sebou" in lekar:
                dny, n = {s // 2 for s in moje} | {den}, 0
                while den - n in dny:
                    n += 1
                if n > lekar["max_dni_za_sebou"]:
                    return False
            if "max_noci_za_sebou" in lekar and smena == "N":
                noci, n = {s // 2 for s in moje if s % 2}, 1
                while den - n in noci:
                    n += 1
                if n > lekar["max_noci_za_sebou"]:
                    return False
            for lim in lekar.get("limity", []):
                if "max" in lim and lim.get("smeny", "*") in ("*", smena):
                    pocet = sum(1 for s in moje if lim.get("smeny", "*") in ("*", "DN"[s % 2])
                                and (lim["za"] == "obdobi" or s // 14 == i // 14))
                    if pocet >= lim["max"]:
                        return False
        # minima: už odslouženo + co ještě teoreticky jde získat musí stačit
        for j, lekar in cfg["lekari"].items():
            for lim in lekar.get("limity", []):
                if "min" not in lim:
                    continue
                od, do = 0, self.sloty
                if lim["za"] == "tyden":
                    od, do = i // 14 * 14, min(do, i // 14 * 14 + 14)
                plati = [s for s in range(od, do) if lim.get("smeny", "*") in ("*", "DN"[s % 2])]
                mam = sum(1 for s in plati if s <= i and j in (tym if s == i else rozpis[s]))
                zbyva = sum(1 for s in plati if s > i and j in self.dostupni[s])
                if mam + zbyva < lim["min"]:
                    return False
        return True


def prohledej(model, rozpis, kontrola, serad):
    """Backtracking (prohledávání do hloubky). Generuje všechna dokončení částečného rozpisu."""
    kontrola()
    i = len(rozpis)
    if i == model.sloty:
        yield list(rozpis)
        return
    tymy = model.tymy[i]
    if serad:       # nejdřív splněné preference a méně vytížení lékaři (mění jen pořadí)
        def cena(tym):
            proti = sum(model.cfg["lekari"][j].get("preferuje", "DN"[i % 2]) != "DN"[i % 2]
                        for j in tym)
            return proti, sum(j in t for j in tym for t in rozpis)
        tymy = sorted(tymy, key=cena)
    for tym in tymy:
        if model.muze(rozpis, tym):
            rozpis.append(tym)
            yield from prohledej(model, rozpis, kontrola, serad)
            rozpis.pop()


def rozdel_praci(model, kolik):
    """Rozvine první směny na disjunktní začátky rozpisu. Každý začátek = jeden úkol."""
    ukoly, hloubka = [[]], 0
    while hloubka < model.sloty and 0 < len(ukoly) < kolik:
        ukoly = [u + [t] for u in ukoly for t in model.tymy[hloubka] if model.muze(u, t)]
        hloubka += 1
    return ukoly


# ---------------------------------------------------------------- pracovní proces
def zapis_log(soubor, text):
    soubor.write(f"{time.strftime('%H:%M:%S')} {text}\n")
    soubor.flush()
    os.fsync(soubor.fileno())                      # na disk hned, přežije i restart systému


class Konec(Exception):
    pass


def pracovnik(n, cfg, slozka, fronta, s):
    """s = slovník sdílených objektů. Pole mají na indexu n jediného zapisovatele = bez zámku."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)   # Ctrl+C řeší jen hlavní proces
    model = Model(cfg)
    log = open(os.path.join(slozka, f"log_{n}.txt"), "a", encoding="utf-8")
    vysl = open(os.path.join(slozka, f"vysledky_{n}.jsonl"), "a", encoding="utf-8")
    zapis_log(log, f"START pid={os.getpid()}")
    uzly, ulozeno, naposledy = 0, 0, time.time()

    def kontrola():
        nonlocal uzly, naposledy
        uzly += 1
        if uzly % 500:                             # synchronizaci řešíme jen občas (rychlost)
            return
        s["uzly"][n] = uzly
        if not s["bezi"].is_set():
            s["stav"][n] = PAUZA
            vysl.flush()
            zapis_log(log, "PAUZA")
            s["bezi"].wait()                       # pasivní čekání, nezatěžuje CPU
            zapis_log(log, "POKRAČUJI")
            s["stav"][n] = POCITA
        if s["stop"].is_set():
            raise Konec
        if time.time() - naposledy > 5:
            naposledy = time.time()
            vysl.flush()
            zapis_log(log, f"PRŮBĚH uzly={uzly} řešení={s['nalezeno'][n]}")

    try:
        while not s["stop"].is_set():
            ukol = fronta.get()                    # blokuje, dokud není úkol
            if ukol is None:                       # zarážka: práce došla
                break
            cislo, zacatek = ukol
            s["stav"][n], s["ukol"][n] = POCITA, cislo
            zapis_log(log, f"BERU úkol={cislo}")
            kontrola()
            for reseni in prohledej(model, zacatek, kontrola, cfg["rezim"] != "vse"):
                if cfg["rezim"] == "limit":
                    with s["celkem"].get_lock():   # "zkontroluj a přičti" musí být atomické
                        if s["celkem"].value >= cfg["limit"]:
                            raise Konec
                        s["celkem"].value += 1
                        if s["celkem"].value == cfg["limit"]:
                            s["stop"].set()
                s["nalezeno"][n] += 1
                if ulozeno < cfg["max_ulozit"]:    # při miliardách řešení by došel disk
                    vysl.write(json.dumps(reseni, ensure_ascii=False) + "\n")
                    ulozeno += 1
            vysl.flush()
            s["hotovo"][n] += 1
            zapis_log(log, f"HOTOVO úkol={cislo} řešení_zatím={s['nalezeno'][n]}")
    except Konec:
        zapis_log(log, "PŘERUŠENO signálem stop")
    except Exception as chyba:
        zapis_log(log, f"CHYBA {chyba!r}")
        raise
    finally:
        s["uzly"][n], s["stav"][n] = uzly, HOTOV
        vysl.close()
        zapis_log(log, f"KONEC uzly={uzly} řešení={s['nalezeno'][n]}")
        log.close()


# ---------------------------------------------------------------- řízení výpočtu
class Vypocet:
    def __init__(self, cfg):
        self.cfg = cfg
        model = Model(cfg)
        pocet = cfg["procesy"] or os.cpu_count()
        # čas + PID: dva současně spuštěné programy si nepřepisují soubory
        self.slozka = os.path.join("behy", f"{time.strftime('%Y%m%d_%H%M%S')}_{os.getpid()}_"
                                           f"{time.time_ns() % 10**6}")
        os.makedirs(self.slozka)
        with open(os.path.join(self.slozka, "konfigurace.json"), "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        chyby = model.proc_nelze()
        for chyba in chyby:
            print("Rozpis nelze sestavit:", chyba)
        ukoly = [] if chyby else rozdel_praci(model, pocet * 50)
        self.ukolu = len(ukoly)
        self.fronta = mp.Queue()
        for dvojice in enumerate(ukoly):
            self.fronta.put(dvojice)
        for _ in range(pocet):
            self.fronta.put(None)
        self.s = {"bezi": mp.Event(), "stop": mp.Event(), "celkem": mp.Value("q", 0)}
        for klic in ("stav", "ukol", "uzly", "nalezeno", "hotovo"):
            self.s[klic] = mp.Array("q", pocet, lock=False)
        self.s["bezi"].set()
        self.procesy = [mp.Process(target=pracovnik, daemon=True,
                                   args=(n, cfg, self.slozka, self.fronta, self.s))
                        for n in range(pocet)]
        self.cas, self.duvod, self.skoncil = 0.0, "", False
        for p in self.procesy:
            p.start()
        self.hlidac = threading.Thread(target=self.hlidej, daemon=True)
        self.hlidac.start()

    def hlidej(self):
        """Vlákno hlavního procesu: měří čas (bez pauz), hlídá timeout a konec procesů."""
        minule = time.monotonic()
        while any(p.is_alive() for p in self.procesy):
            time.sleep(0.05)
            ted = time.monotonic()
            if self.s["bezi"].is_set():
                self.cas += ted - minule
            minule = ted
            if self.cfg["rezim"] == "timeout" and self.cas >= self.cfg["timeout"]:
                self.duvod = "vypršel časový limit"
                self.ukonci_signal()
        if any(p.exitcode != 0 for p in self.procesy):
            self.duvod = "některý proces havaroval nebo byl násilně ukončen, výsledek NENÍ úplný"
        elif not self.duvod:
            if sum(self.s["hotovo"]) == self.ukolu:
                self.duvod = "prohledán celý prostor, výsledek je úplný"
            elif self.cfg["rezim"] == "limit" and self.s["celkem"].value >= self.cfg["limit"]:
                self.duvod = "dosažen limit N"
            else:
                self.duvod = "zastaveno uživatelem"
        self.skoncil = True
        print(f"\n>>> Výpočet skončil: {self.duvod}. Řešení: {sum(self.s['nalezeno'])}, "
              f"čas {self.cas:.1f} s")

    def ukonci_signal(self):
        self.s["stop"].set()
        self.s["bezi"].set()                       # probudí i pozastavené, ať mohou skončit

    def ukonci(self):
        self.ukonci_signal()
        for p in self.procesy:
            p.join(1)
            if p.is_alive():
                p.terminate()
        self.fronta.cancel_join_thread()           # nezpracované úkoly nebrání ukončení
        self.hlidac.join()

    def stav(self):
        rezim = self.cfg["rezim"]
        print(f"Režim {rezim}, čas {self.cas:.1f} s, úkoly {sum(self.s['hotovo'])}/{self.ukolu}, "
              f"řešení {sum(self.s['nalezeno'])}" + (f" ({self.duvod})" if self.skoncil else ""))
        for n, p in enumerate(self.procesy):
            stav = STAVY[self.s["stav"][n]]
            if not self.s["bezi"].is_set() and p.is_alive():
                stav = "pauza"
            if p.exitcode not in (None, 0):
                stav = "HAVÁRIE"
            print(f"  P{n} pid={p.pid} {stav:8} úkol={self.s['ukol'][n]:<6} "
                  f"hotových={self.s['hotovo'][n]:<5} uzly={self.s['uzly'][n]:<10} "
                  f"řešení={self.s['nalezeno'][n]}")


# ---------------------------------------------------------------- nezávislé ověření
def poruseni(cfg, rozpis):
    """Kontrola HOTOVÉHO rozpisu, napsaná nezávisle na generátoru. Vrací seznam chyb."""
    chyby, model = [], Model(cfg)
    for i, tym in enumerate(rozpis):
        if tuple(tym) not in model.tymy[i]:
            chyby.append(f"směna {i // 2 + 1}{'DN'[i % 2]}: složení týmu porušuje pravidla")
    for j, lekar in cfg["lekari"].items():
        mam = [(i // 2, "DN"[i % 2]) for i, tym in enumerate(rozpis) if j in tym]
        for d in range(cfg["dny"]):
            if sum(den == d for den, _ in mam) > cfg["max_smen_denne"]:
                chyby.append(f"{j}: příliš směn v den {d + 1}")
            if cfg["po_nocni_ne_denni"] and (d, "N") in mam and (d + 1, "D") in mam:
                chyby.append(f"{j}: denní po noční, den {d + 2}")
        for klic, dny in (("max_dni_za_sebou", {d for d, _ in mam}),
                          ("max_noci_za_sebou", {d for d, s in mam if s == "N"})):
            if klic in lekar:
                for d in range(cfg["dny"] - lekar[klic]):
                    if all(d + k in dny for k in range(lekar[klic] + 1)):
                        chyby.append(f"{j}: porušeno {klic}")
        for lim in lekar.get("limity", []):
            delka = 7 if lim["za"] == "tyden" else cfg["dny"]
            for od in range(0, cfg["dny"], delka):
                n = sum(od <= d < od + delka and lim.get("smeny", "*") in ("*", s) for d, s in mam)
                if not lim.get("min", 0) <= n <= lim.get("max", 10**6):
                    chyby.append(f"{j}: počet služeb {n} nesplňuje {lim}")
    return chyby


def over_uplnost(cfg):
    """Porovná backtracking s hrubou silou (všechny kombinace). Jen pro malá zadání."""
    model, velikost = Model(cfg), 1
    for t in model.tymy:
        velikost *= max(1, len(t))
    if velikost > 200000:
        print(f"Zadání je pro hrubou sílu moc velké ({velikost:.1e} kombinací).")
        return
    hrubou = sum(not poruseni(cfg, r) for r in product(*model.tymy))
    chytre = sum(1 for _ in prohledej(model, [], lambda: None, False))
    print(f"Hrubá síla: {hrubou}, backtracking: {chytre} ->",
          "SHODA" if hrubou == chytre else "NESHODA!")


# ---------------------------------------------------------------- funkce navíc
def uvolneni(cfg):
    """Vytvoří varianty zadání, v každé je uvolněno právě jedno pravidlo."""
    def kopie():
        return json.loads(json.dumps(cfg))
    for j, lekar in cfg["lekari"].items():
        for klic in ("nemuze", "limity", "max_dni_za_sebou", "max_noci_za_sebou"):
            if lekar.get(klic):
                k = kopie()
                del k["lekari"][j][klic]
                yield f"zrušit '{klic}' u lékaře {j}", k
    for cast in ("vyzaduje", "zakazane_dvojice", "jen_s", "pevne"):
        for i, p in enumerate(cfg[cast]):
            k = kopie()
            del k[cast][i]
            yield f"zrušit {cast}: {p}", k
    k = kopie()
    for p in k["obsazeni"]:
        p["pocet"] = max(0, p["pocet"] - 1)
    yield "snížit obsazení všech směn o 1 lékaře", k
    if cfg["po_nocni_ne_denni"]:
        k = kopie()
        k["po_nocni_ne_denni"] = False
        yield "povolit denní po noční (POZOR: 24 h, neetické)", k


def proc_to_nejde(cfg):
    print("Zkouším uvolňovat pravidla po jednom (max 3 s na pokus)...")
    for popis, varianta in uvolneni(cfg):
        model, konec = Model(varianta), time.monotonic() + 3

        def kontrola():
            if time.monotonic() > konec:
                raise TimeoutError
        try:
            if not model.proc_nelze() and next(prohledej(model, [], kontrola, True), None):
                print("  POMŮŽE:", popis)
            else:
                print("  nepomůže:", popis)
        except TimeoutError:
            print("  nerozhodnuto:", popis)


# ---------------------------------------------------------------- výstupy
def vysledky(v):
    reseni = []
    for soubor in glob.glob(os.path.join(v.slozka, "vysledky_*.jsonl")):
        with open(soubor, encoding="utf-8") as f:
            reseni += [json.loads(r) for r in f if r.endswith("\n")]   # jen celé řádky
    if not reseni:
        print("Zatím není žádné uložené řešení.")
        return
    cislo = input(f"Které řešení zobrazit (1-{len(reseni)}) [1]: ") or "1"
    if not 1 <= int(cislo) <= len(reseni):
        raise ValueError("takové řešení není")
    rozpis = reseni[int(cislo) - 1]
    radky = [[f"{d + 1}. {DNY[d % 7]}", ", ".join(rozpis[2 * d]), ", ".join(rozpis[2 * d + 1])]
             for d in range(v.cfg["dny"])]
    sirka = max(len(r[1]) for r in radky) + 2
    print(f"\n{'Den':8}{'Denní':{sirka}}Noční")
    for den, denni, nocni in radky:
        print(f"{den:8}{denni:{sirka}}{nocni}")
    print("\nPočty služeb (denní + noční):")
    for j in v.cfg["lekari"]:
        d = sum(j in t for t in rozpis[0::2])
        n = sum(j in t for t in rozpis[1::2])
        print(f"  {j:10} {d} + {n} = {d + n}")
    chyby = poruseni(v.cfg, rozpis)
    print("Nezávislá kontrola:", "; ".join(chyby) if chyby else "všechna pravidla splněna")
    if input("Uložit do CSV pro Excel? (a/n): ") == "a":
        cesta = os.path.join(v.slozka, f"rozpis_{cislo}.csv")
        with open(cesta, "w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f, delimiter=";").writerows([["Den", "Denní", "Noční"]] + radky)
        print("Uloženo:", cesta)


def analyza_logu():
    behy = sorted(glob.glob(os.path.join("behy", "*")))
    for i, b in enumerate(behy[-10:], 1):
        print(f"  {i}) {b}")
    if not behy:
        return
    beh = behy[-10:][int(input("Číslo běhu: ")) - 1]
    for soubor in sorted(glob.glob(os.path.join(beh, "log_*.txt"))):
        with open(soubor, encoding="utf-8") as f:
            radky = f.read().splitlines()
        vzato = [r.split("úkol=")[1] for r in radky if " BERU " in r]
        hotovo = [r.split("úkol=")[1].split()[0] for r in radky if " HOTOVO " in r]
        konec = "řádně" if " KONEC " in radky[-1] else "NEDOKONČEN (ještě běží, nebo pád/restart)"
        print(f"{os.path.basename(soubor)}: vzal {len(vzato)}, dokončil {len(hotovo)}, "
              f"rozpracované {sorted(set(vzato) - set(hotovo))}, konec {konec}")
        print("   poslední záznam:", radky[-1])


# ---------------------------------------------------------------- menu
MENU = """
 1) Načíst konfiguraci      2) Nastavit režim a počet procesů
 3) Spustit generování      4) Stav výpočtu
 5) Pauza                   6) Pokračovat (resume)
 7) Restart od začátku      8) Zobrazit výsledky
 9) Proč to nejde?         10) Ověřit úplnost (malá zadání)
11) Analýza logů            0) Ukončit aplikaci"""


def vyber_soubor():
    nalezene = sorted(glob.glob(os.path.join(ASSETS, "*.json")))
    for i, s in enumerate(nalezene, 1):
        print(f"  {i}) {os.path.basename(s)}")
    x = input("Číslo nebo cesta k souboru: ")
    cesta = nalezene[int(x) - 1] if x.isdigit() else x
    cfg = nacti(cesta)
    print(f"Načteno {cesta}: {len(cfg['lekari'])} lékařů, {cfg['dny']} dní.")
    eticka_varovani(cfg)
    return cfg, cesta


def nastav_rezim(cfg):
    rezim = input(f"Režim vse/limit/timeout [{cfg['rezim']}]: ") or cfg["rezim"]
    if rezim not in ("vse", "limit", "timeout"):
        raise ValueError("neznámý režim")
    cfg["rezim"] = rezim
    if rezim != "vse":
        popis = "N" if rezim == "limit" else "Sekundy"
        cfg[rezim] = max(1, int(input(f"{popis} [{cfg[rezim]}]: ") or cfg[rezim]))
    cfg["procesy"] = max(0, int(input(f"Procesů, 0 = dle CPU [{cfg['procesy']}]: ")
                                or cfg["procesy"]))


def spust(cfg, predchozi):
    """Ukončí předchozí výpočet (pokud nějaký byl) a spustí nový."""
    if predchozi is not None:
        predchozi.ukonci()
    v = Vypocet(cfg.copy())
    print("Spuštěno, výsledky a logy:", v.slozka)
    return v


def main():
    cfg, soubor, v = None, "", None
    while True:
        print(MENU)
        try:
            volba = input("Volba: ").strip()
            bezi = v is not None and not v.skoncil
            match volba:
                case "0":
                    break
                case "1":
                    cfg, soubor = vyber_soubor()
                case "11":
                    analyza_logu()

                # volby, které potřebují spuštěný výpočet
                case "4" | "5" | "6" | "8" if v is None:
                    print("Žádný výpočet zatím nebyl spuštěn.")
                case "4":
                    v.stav()
                case "5":
                    v.s["bezi"].clear()
                    print("Pozastaveno." if bezi else "Výpočet už neběží.")
                case "6":
                    v.s["bezi"].set()
                    print("Pokračuje." if bezi else "Výpočet už neběží.")
                case "8":
                    vysledky(v)

                # volby, které potřebují načtenou konfiguraci
                case "2" | "3" | "7" | "9" | "10" if cfg is None:
                    print("Nejdřív načtěte konfiguraci (volba 1).")
                case "2":
                    nastav_rezim(cfg)
                case "3" if bezi:
                    print("Výpočet už běží, použijte restart (7).")
                case "3":
                    v = spust(cfg, v)
                case "7":       # restart znovu načte soubor = projeví se změny pravidel
                    nastaveni = {k: cfg[k] for k in ("rezim", "limit", "timeout", "procesy")}
                    cfg = {**nacti(soubor), **nastaveni}
                    v = spust(cfg, v)
                case "9":
                    proc_to_nejde(cfg)
                case "10":
                    over_uplnost(cfg)

                case _:
                    print("Neplatná volba.")
        except (KeyboardInterrupt, EOFError):
            break
        except (OSError, ValueError, KeyError, IndexError, TypeError) as chyba:
            print("CHYBA:", chyba)
    if v is not None:
        v.ukonci()
    print("Aplikace ukončena.")


if __name__ == "__main__":
    mp.freeze_support()
    main()