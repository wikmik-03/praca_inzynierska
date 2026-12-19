
from machine import Pin, I2C, SoftI2C
import time

class Czujniki:
    HTU31D = 0x40
    BH1750 = 0x23
    ADRES_OLED = 0x3C
    WLACZ_OLED = True
    UZYJ_PROGRAMOWEGO_I2C = False

    def __init__(self):
        if self.UZYJ_PROGRAMOWEGO_I2C:
            self.i2c = SoftI2C(scl=Pin(22), sda=Pin(21),
                               freq=50000, timeout=10000)
        else:
            self.i2c = I2C(0, scl=Pin(22), sda=Pin(21), freq=100000)
        self.urzadzenia = self.i2c.scan()
        print('I2C:', [hex(adres) for adres in self.urzadzenia])
        self.oled = None
        self.swiatlo_gotowe = False
        self.ponowny_skan = False
        if self.BH1750 in self.urzadzenia:
            if self.uruchom_pomiar_swiatla():
                time.sleep_ms(180)
        if self.WLACZ_OLED and self.ADRES_OLED in self.urzadzenia:
            try:
                import ssd1306
                self.oled = ssd1306.SSD1306_I2C(128, 64, self.i2c,
                                                addr=self.ADRES_OLED)
            except Exception as blad:
                print('OLED niedostepny:', blad)
        else:
            print('OLED niewykryty lub wylaczony')

    def uruchom_pomiar_swiatla(self):
        try:
            self.i2c.writeto(self.BH1750, b'\x10')
            self.swiatlo_gotowe = True
            return True
        except OSError as blad:
            self.swiatlo_gotowe = False
            print('BH1750:', blad)
            return False

    def odczytaj_htu31d(self):
        self.i2c.writeto(self.HTU31D, b'\x40')
        time.sleep_ms(20)
        self.i2c.writeto(self.HTU31D, b'\x00')
        time.sleep_ms(20)
        dane = self.i2c.readfrom(self.HTU31D, 6)
        temperatura = -40 + 165 * ((dane[0] << 8) | dane[1]) / 65535
        wilgotnosc = 100 * ((dane[3] << 8) | dane[4]) / 65535
        return temperatura, wilgotnosc

    def odczytaj_bh1750(self):
        if not self.swiatlo_gotowe:
            self.uruchom_pomiar_swiatla()
            return None
        dane = self.i2c.readfrom(self.BH1750, 2)
        return ((dane[0] << 8) | dane[1]) / 1.2

    def odczytaj(self):
        wyniki = {'temperature': None, 'humidity': None, 'lux': None}
        if self.ponowny_skan:
            try:
                self.urzadzenia = self.i2c.scan()
                print('I2C ponowny skan:', [hex(adres) for adres in self.urzadzenia])
            except OSError as blad:
                print('I2C scan:', blad)
                return wyniki
        self.ponowny_skan = False
        if self.HTU31D in self.urzadzenia:
            try:
                temperatura, wilgotnosc = self.odczytaj_htu31d()
                wyniki['temperature'] = round(temperatura, 2)
                wyniki['humidity'] = round(wilgotnosc, 2)
            except OSError as blad:
                print('HTU31D:', blad)
                self.ponowny_skan = True
        else:
            self.ponowny_skan = True
        if self.BH1750 in self.urzadzenia:
            try:
                oswietlenie = self.odczytaj_bh1750()
                if oswietlenie is not None:
                    wyniki['lux'] = round(oswietlenie, 2)
                elif not self.swiatlo_gotowe:
                    self.ponowny_skan = True
            except OSError as blad:
                self.swiatlo_gotowe = False
                self.ponowny_skan = True
                print('BH1750:', blad)
        else:
            self.swiatlo_gotowe = False
            self.ponowny_skan = True
        return wyniki

    def wyswietl(self, temperatura, wilgotnosc, oswietlenie, halas=None):
        if self.oled is None:
            return
        def formatuj(wartosc, jednostka, miejsca_po_przecinku=1):
            if wartosc is None:
                return '--'
            return (('{:.' + str(miejsca_po_przecinku) + 'f}').format(wartosc)) + jednostka
        try:
            self.oled.fill(0)
            self.oled.text('WYNIKI POMIAROW', 0, 0)
            self.oled.hline(0, 12, 128, 1)
            self.oled.text('Temp: '+formatuj(temperatura, ' C'), 0, 17)
            self.oled.text('Wilg: '+formatuj(wilgotnosc, ' %'), 0, 29)
            self.oled.text('Lux: '+formatuj(oswietlenie, '', 0), 0, 41)
            self.oled.text('SPL: '+formatuj(halas, ' dB'), 0, 53)
            self.oled.show()
        except OSError as blad:
            print('OLED:', blad)
            self.oled = None
