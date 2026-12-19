import network
import socket
import time
import json
from silnik import Silnik
from sterowanie import Sterowanie


PIN_AIN1 = 25
PIN_AIN2 = 26

NAZWA_SIECI = "POJAZD-ESP32"
HASLO_SIECI = "ZmienToHaslo"  # Haslo jest przykladowe ustaw wlasne na ESP32.
LIMIT_NAPEDU_MS = 700       # Brak poprawnych polecen = zaprzestanie pracy
LIMIT_SKRETU_MS = 700

silnik = Silnik(PIN_AIN1, PIN_AIN2)
sterowanie = Sterowanie()
czas_ostatniego_polecenia_napedu = None
czas_ostatniego_polecenia_skretu = None
ostatni_numer_napedu = -1
ostatni_numer_skretu = -1

# Pomiary w pamieci HTTP nie czeka na caly cykl pomiarowy.
czujniki = None
mikrofon = None
pomiary = {"temperature": None, "humidity": None, "lux": None,
                "noise_dbfs": None, "noise_spl": None, "noise_max_spl": None,
                "uptime_ms": 0}
czas_uruchomienia = time.ticks_ms()
czas_ostatniego_pomiaru = time.ticks_add(czas_uruchomienia, -1000)
czas_ostatniego_odczytu_mikrofonu = time.ticks_add(czas_uruchomienia, -1000)
czas_ostatniego_raportu_halasu = czas_uruchomienia
suma_halasu = 0.0
liczba_odczytow_halasu = 0
maksimum_halasu = None


def inicjalizuj_czujniki():
    global czujniki, mikrofon
    try:
        from czujniki import Czujniki
        Czujniki.WLACZ_OLED = True
        czujniki = Czujniki()
    except Exception as blad:
        print("I2C init error:", blad)
    try:
        from mikrofon import Mikrofon
        mikrofon = Mikrofon(czestotliwosc_probkowania=16000, liczba_probek=512)
    except Exception as blad:
        print("INMP441 init error:", blad)


def aktualizuj_pomiary():
    global czas_ostatniego_pomiaru, czas_ostatniego_odczytu_mikrofonu, czas_ostatniego_raportu_halasu, suma_halasu, liczba_odczytow_halasu, maksimum_halasu
    teraz = time.ticks_ms()
    if mikrofon is not None and time.ticks_diff(teraz, czas_ostatniego_odczytu_mikrofonu) >= 50:
        czas_ostatniego_odczytu_mikrofonu = teraz
        try:
            dbfs = mikrofon.odczytaj_dbfs()
            if dbfs is not None:
                suma_halasu += 10 ** (dbfs / 10)
                liczba_odczytow_halasu += 1
                if maksimum_halasu is None or dbfs > maksimum_halasu:
                    maksimum_halasu = dbfs
        except Exception as blad:
            print("INMP441 read error:", blad)
    if time.ticks_diff(teraz, czas_ostatniego_raportu_halasu) >= 1000:
        import math
        if liczba_odczytow_halasu:
            srednia = 10 * math.log10(suma_halasu / liczba_odczytow_halasu)
            pomiary["noise_dbfs"] = round(srednia, 1)
            pomiary["noise_spl"] = mikrofon.przelicz_na_spl(srednia)
            pomiary["noise_max_spl"] = mikrofon.przelicz_na_spl(maksimum_halasu)
        else:
            for klucz in ("noise_dbfs", "noise_spl", "noise_max_spl"):
                pomiary[klucz] = None
        suma_halasu, liczba_odczytow_halasu, maksimum_halasu = 0.0, 0, None
        czas_ostatniego_raportu_halasu = teraz
    if czujniki is not None and time.ticks_diff(teraz, czas_ostatniego_pomiaru) >= 1000:
        czas_ostatniego_pomiaru = teraz
        try:
            pomiary.update(czujniki.odczytaj())
            czujniki.wyswietl(pomiary["temperature"], pomiary["humidity"],
                          pomiary["lux"], pomiary["noise_spl"])
        except Exception as blad:
            print("Environment read error:", blad)
    pomiary["uptime_ms"] = time.ticks_diff(teraz, czas_uruchomienia)


def uruchom_punkt_dostepowy():
    try:
        typ_punktu_dostepowego = getattr(network, "AP_IF")
    except AttributeError:
        typ_punktu_dostepowego = getattr(network.WLAN, "IF_AP")
    punkt_dostepowy = network.WLAN(typ_punktu_dostepowego)
    punkt_dostepowy.active(False)
    punkt_dostepowy.active(True)

    try:
        tryb = getattr(network, "AUTH_WPA2_PSK", 3)
        punkt_dostepowy.config(essid=NAZWA_SIECI, password=HASLO_SIECI, authmode=tryb)
        zabezpieczenie = punkt_dostepowy.config("authmode")
    except (TypeError, ValueError, OSError, AttributeError):
        punkt_dostepowy.config(ssid=NAZWA_SIECI, key=HASLO_SIECI, security=3)
        zabezpieczenie = punkt_dostepowy.config("security")

    if zabezpieczenie == 0:
        raise RuntimeError("Wi-Fi jest otwarte - odmowa uruchomienia bez WPA2")
    print("Tryb zabezpieczen Wi-Fi:", zabezpieczenie, "(3 = WPA2)")
    return punkt_dostepowy


def sprawdz_bezpieczenstwo():
    global czas_ostatniego_polecenia_napedu, czas_ostatniego_polecenia_skretu
    teraz = time.ticks_ms()
    if czas_ostatniego_polecenia_napedu is not None and time.ticks_diff(teraz, czas_ostatniego_polecenia_napedu) > LIMIT_NAPEDU_MS:
        silnik.zatrzymaj()
        czas_ostatniego_polecenia_napedu = None
    if czas_ostatniego_polecenia_skretu is not None and time.ticks_diff(teraz, czas_ostatniego_polecenia_skretu) > LIMIT_SKRETU_MS:
        sterowanie.zatrzymaj()
        czas_ostatniego_polecenia_skretu = None


def pobierz_parametry(sciezka):
    parametry = {}
    if "?" not in sciezka:
        return parametry
    for fragment in sciezka.split("?", 1)[1].split("&"):
        if "=" in fragment:
            klucz, wartosc = fragment.split("=", 1)
            parametry[klucz] = wartosc
    return parametry


def wyslij_tekst(polaczenie, tresc, kod_odpowiedzi="200 OK", typ_tresci="application/json"):
    if isinstance(tresc, str):
        tresc = tresc.encode("utf-8")
    naglowek = (
        "HTTP/1.1 " + kod_odpowiedzi + "\r\n" +
        "Content-Type: " + typ_tresci + "; charset=utf-8\r\n" +
        "Cache-Control: no-store\r\n" +
        "Connection: close\r\n" +
        "Content-Length: " + str(len(tresc)) + "\r\n\r\n"
    )
    polaczenie.write(naglowek.encode("utf-8"))
    polaczenie.write(tresc)


def wyslij_json(polaczenie, dane, kod_odpowiedzi="200 OK"):
    wyslij_tekst(polaczenie, json.dumps(dane), kod_odpowiedzi)


def udostepnij_strone(polaczenie):
    import os
    try:
        dlugosc = os.stat("index.html")[6]
    except OSError:
        print("BRAK index.html w katalogu glownym ESP32")
        wyslij_json(polaczenie, {"ok": False, "error": "index.html missing"}, "404 Not Found")
        return
    naglowek = (
        "HTTP/1.1 200 OK\r\n"
        "Content-Type: text/html; charset=utf-8\r\n"
        "Cache-Control: no-store\r\n"
        "Connection: close\r\n"
        "Content-Length: " + str(dlugosc) + "\r\n\r\n"
    )
    polaczenie.write(naglowek.encode("utf-8"))
    with open("index.html", "rb") as plik:
        while True:
            fragment = plik.read(1024)
            if not fragment:
                break
            polaczenie.write(fragment)


def obsluz_zadanie(polaczenie, sciezka):
    global czas_ostatniego_polecenia_napedu, czas_ostatniego_polecenia_skretu, ostatni_numer_napedu, ostatni_numer_skretu

    if sciezka == "/" or sciezka.startswith("/index.html"):
        udostepnij_strone(polaczenie)
        return

    if sciezka.split("?", 1)[0] in ("/api/sensors", "/api/data"):
        dane = dict(pomiary)
        dane["ok"] = True
        wyslij_json(polaczenie, dane)
        return

    if sciezka.startswith("/api/status"):
        wyslij_json(polaczenie, {
            "ok": True,
            "drive": silnik.kierunek,
            "speed": silnik.wypelnienie_proc,
            "steering_ready": sterowanie.gotowy,
            "steering": sterowanie.kierunek
        })
        return

    if sciezka.startswith("/api/drive"):
        parametry = pobierz_parametry(sciezka)
        kierunek = parametry.get("dir", "stop")
        if kierunek not in ("forward", "backward", "stop"):
            wyslij_json(polaczenie, {"ok": False, "error": "invalid direction"}, "400 Bad Request")
            return
        try:
            numer_sekwencyjny = int(parametry.get("seq", "0"))
            wypelnienie_proc = int(parametry.get("speed", "0"))
            if not 0 <= wypelnienie_proc <= 100:
                raise ValueError("speed outside range")
        except ValueError:
            wyslij_json(polaczenie, {"ok": False, "error": "invalid value"}, "400 Bad Request")
            return

        # Odrzuc starsze polecenia HTTP, gdy dotra w odwrotnej kolejnosci.
        if numer_sekwencyjny > ostatni_numer_napedu:
            ostatni_numer_napedu = numer_sekwencyjny
            if kierunek == "stop":
                silnik.zatrzymaj()
                czas_ostatniego_polecenia_napedu = None
            else:
                silnik.jedz(kierunek, wypelnienie_proc)
                czas_ostatniego_polecenia_napedu = time.ticks_ms() if silnik.wypelnienie_proc else None
        wyslij_json(polaczenie, {"ok": True, "drive": silnik.kierunek, "speed": silnik.wypelnienie_proc})
        return

    if sciezka.startswith("/api/steer"):
        parametry = pobierz_parametry(sciezka)
        kierunek = parametry.get("dir", "stop")
        if kierunek not in ("left", "right", "stop"):
            wyslij_json(polaczenie, {"ok": False, "error": "invalid direction"}, "400 Bad Request")
            return
        try:
            numer_sekwencyjny = int(parametry.get("seq", "0"))
        except ValueError:
            wyslij_json(polaczenie, {"ok": False, "error": "invalid seq"}, "400 Bad Request")
            return
        if not sterowanie.gotowy and kierunek != "stop":
            wyslij_json(polaczenie, {"ok": False, "error": "steering_not_installed"}, "503 Service Unavailable")
            return
        if numer_sekwencyjny > ostatni_numer_skretu:
            ostatni_numer_skretu = numer_sekwencyjny
            poprawne = sterowanie.polecenie(kierunek)
            if not poprawne:
                wyslij_json(polaczenie, {"ok": False, "error": "steering_not_configured"}, "503 Service Unavailable")
                return
            czas_ostatniego_polecenia_skretu = time.ticks_ms() if kierunek != "stop" else None
        wyslij_json(polaczenie, {"ok": True, "steering": sterowanie.kierunek})
        return

    wyslij_json(polaczenie, {"ok": False, "error": "not found"}, "404 Not Found")


def program_glowny():
    global czas_ostatniego_polecenia_napedu
    silnik.zatrzymaj()
    punkt_dostepowy = uruchom_punkt_dostepowy()
    ip = punkt_dostepowy.ifconfig()[0]
    print("Wi-Fi:", NAZWA_SIECI)
    print("Haslo:", HASLO_SIECI)
    print("Adres panelu: http://" + ip)
    print("Skret gotowy:", sterowanie.gotowy)
    import os
    print("Pliki na ESP32:", os.listdir())
    if "index.html" not in os.listdir():
        print("UWAGA: brakuje index.html w katalogu glownym!")

    serwer = socket.socket()
    serwer.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    serwer.bind(("0.0.0.0", 80))
    serwer.listen(3)
    serwer.settimeout(0.015)
    print("Serwer HTTP uruchomiony na porcie 80")
    try:
        inicjalizuj_czujniki()
        while True:
            sprawdz_bezpieczenstwo()
            sterowanie.aktualizuj()
            aktualizuj_pomiary()
            sprawdz_bezpieczenstwo()
            try:
                polaczenie, adres = serwer.accept()
            except OSError:
                continue
            try:
                polaczenie.settimeout(0.25)
                dane = polaczenie.recv(1024)
                if dane:
                    pierwszy_wiersz = dane.split(b"\r\n", 1)[0].split(b" ")
                    if len(pierwszy_wiersz) >= 2 and pierwszy_wiersz[0] == b"GET":
                        obsluz_zadanie(polaczenie, pierwszy_wiersz[1].decode("utf-8"))
                    else:
                        wyslij_json(polaczenie, {"ok": False, "error": "GET only"}, "405 Method Not Allowed")
            except OSError:

                pass
            except Exception as blad:
                print("HTTP error:", blad)
                silnik.zatrzymaj()
                czas_ostatniego_polecenia_napedu = None
            finally:
                polaczenie.close()
                sprawdz_bezpieczenstwo()
    finally:
        silnik.zatrzymaj()
        sterowanie.zatrzymaj()
        serwer.close()


program_glowny()
