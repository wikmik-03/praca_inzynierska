from machine import Pin, PWM

class Silnik:
    def __init__(self, pin_ain1, pin_ain2, czestotliwosc_pwm=20000):
        self.wejscie1 = PWM(Pin(pin_ain1, Pin.OUT), freq=czestotliwosc_pwm, duty_u16=0)
        self.wejscie2 = PWM(Pin(pin_ain2, Pin.OUT), freq=czestotliwosc_pwm, duty_u16=0)
        self.kierunek = "stop"
        self.wypelnienie_proc = 0

    def zatrzymaj(self):
        self.wejscie1.duty_u16(0)
        self.wejscie2.duty_u16(0)
        self.kierunek = "stop"
        self.wypelnienie_proc = 0

    def jedz(self, kierunek, wypelnienie_proc):
        if kierunek not in ("forward", "backward"):
            self.zatrzymaj()
            return
        wypelnienie_proc = max(0, min(100, int(wypelnienie_proc)))
        if wypelnienie_proc == 0:
            self.zatrzymaj()
            return
        wartosc_pwm = wypelnienie_proc * 65535 // 100

        self.wejscie1.duty_u16(0)
        self.wejscie2.duty_u16(0)
        if kierunek == "forward":
            self.wejscie1.duty_u16(wartosc_pwm)
        else:
            self.wejscie2.duty_u16(wartosc_pwm)
        self.kierunek = kierunek
        self.wypelnienie_proc = wypelnienie_proc

