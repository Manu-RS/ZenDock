from test.test_accelerometer import AccelerometerTest
from test.test_buzzer import BuzzerTest
from test.test_dht22 import DHT22Test
from test.test_encoder import EncoderTest
from test.test_gy2561 import GY2561Test
from test.test_hall_sensor import HallSensorTest
from test.test_ir import IRTest
from test.test_led import LedTest
from test.test_pir import PIRTest
from test.test_potentiometer import PotentiometerTest
from test.test_servo import ServoTest
from test.test_step_motor import StepMotorTest
from test.test_ultrasonic import UltrasonicTest


class TestRunner:

    TESTS = (
        ("accelerometer", AccelerometerTest),
        ("buzzer", BuzzerTest),
        ("dht22", DHT22Test),
        ("encoder", EncoderTest),
        ("gy2561", GY2561Test),
        ("hall", HallSensorTest),
        ("ir", IRTest),
        ("led", LedTest),
        ("pir", PIRTest),
        ("potentiometer", PotentiometerTest),
        ("servo", ServoTest),
        ("stepper", StepMotorTest),
        ("ultrasonic", UltrasonicTest),
    )

    # Restituisce l'elenco dei nomi testabili uno ad uno
    def list_tests(self):
        return [key for key, _ in self.TESTS]

    # Esegue un singolo test identificato per nome (es. 'dht22', 'servo', 'ultrasonic')
    def run_by_name(self, name, **kwargs):
        target = name.strip().lower()
        for key, test_cls in self.TESTS:
            if key == target:
                test_instance = test_cls()
                test_instance.run(**kwargs)
                return True
        raise ValueError(f"Unknown sensor test: {name}. Available: {', '.join(self.list_tests())}")

    # Avvia un menu interattivo su seriale/REPL per testare un sensore alla volta
    def run_menu(self):
        while True:
            print("\n=== Menu Test Sensori ZenDock ===")
            for idx, (key, test_cls) in enumerate(self.TESTS, 1):
                print(f"{idx:2d}. {test_cls.name} ({key})")
            print(" q. Esci")

            choice = input("Seleziona il sensore da testare > ").strip().lower()
            if choice in ("q", "quit", "exit"):
                print("Uscita dal menu test.")
                break

            selected_cls = None
            if choice.isdigit():
                index = int(choice) - 1
                if 0 <= index < len(self.TESTS):
                    selected_cls = self.TESTS[index][1]
            else:
                for key, test_cls in self.TESTS:
                    if key == choice:
                        selected_cls = test_cls
                        break

            if selected_cls is None:
                print("Scelta non valida. Inserisci un numero o il nome del sensore.")
                continue

            selected_cls().run()


if __name__ == "__main__":
    TestRunner().run_menu()
