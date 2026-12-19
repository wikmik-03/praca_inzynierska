from machine import I2S, Pin
from array import array
import math

CZULOSC_MIKROFONU_DBFS = -26.0
POZIOM_ODNIESIENIA_SPL_DB = 94.0


KOREKTA_RMS_SINUS_DBFS = 3.0103


class Mikrofon:
    def __init__(self, czestotliwosc_probkowania=16000, liczba_probek=1024,
                 korekta_db=0.0):
        self.korekta_db = float(korekta_db)
        self.probki = array('i', [0] * liczba_probek)
        self.i2s = I2S(
            0,
            sck=Pin(14),
            ws=Pin(15),
            sd=Pin(32),
            mode=I2S.RX,
            bits=32,
            format=I2S.MONO,
            rate=czestotliwosc_probkowania,
            ibuf=16000,
        )

    def odczytaj_dbfs(self):
        liczba_bajtow = self.i2s.readinto(self.probki)
        liczba = liczba_bajtow // 4
        if liczba < 1:
            return None

        suma = 0
        suma_kwadratow = 0
        for indeks in range(liczba):
            probka = self.probki[indeks] >> 8
            suma += probka
            suma_kwadratow += probka * probka

        srednia = suma / liczba
        moc = suma_kwadratow / liczba - srednia * srednia
        if moc <= 0:
            return None
        rms = math.sqrt(moc) / 8388608.0
        return round(20.0 * math.log10(rms), 1)

    def przelicz_na_spl(self, dbfs):
        if dbfs is None:
            return None
        dbfs_odniesienie_sinus = dbfs + KOREKTA_RMS_SINUS_DBFS
        spl = POZIOM_ODNIESIENIA_SPL_DB + (dbfs_odniesienie_sinus - CZULOSC_MIKROFONU_DBFS)
        return round(spl + self.korekta_db, 1)

    def odczytaj_poziomy(self):
        dbfs = self.odczytaj_dbfs()
        return dbfs, self.przelicz_na_spl(dbfs)

    def odczytaj_spl(self):
        return self.przelicz_na_spl(self.odczytaj_dbfs())

    def zakoncz(self):
        self.i2s.deinit()

