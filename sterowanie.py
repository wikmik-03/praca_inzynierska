from machine import Pin, PWM

class Sterowanie:
    LEWO_US = 1300
    SRODEK_US = 1800
    PRAWO_US = 2300

    def __init__(self):
        self.serwo = PWM(Pin(18), freq=50)
        self.gotowy = True
        self.kierunek = 'stop'
        self.ustaw_polozenie(self.SRODEK_US)

    def ustaw_polozenie(self, impuls_us):
        if hasattr(self.serwo, 'duty_ns'):
            self.serwo.duty_ns(impuls_us * 1000)
        else:
            self.serwo.duty(round(impuls_us * 1023 / 20000))

    def polecenie(self, kierunek):
        polozenia = {'left': self.LEWO_US, 'right': self.PRAWO_US,
                     'stop': self.SRODEK_US}
        if kierunek not in polozenia:
            return False
        self.ustaw_polozenie(polozenia[kierunek])
        self.kierunek = kierunek
        return True

    def zatrzymaj(self):
        self.polecenie('stop')

    def aktualizuj(self):
        pass
