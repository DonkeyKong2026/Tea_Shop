"""Test ONE part of the machine at a time, on the Pi, with the same classes and values main.py uses.
Listed in the order the drink cycle uses them.

Run `python3 pins.py` first (edit/check the pin layout; `python3 pins.py --check` also looks for the I2C chips), then from this folder:
    python3 bench.py range       HC-SR04 live distance for 10 s; hold a card ~3 cm away   (TRIG GPIO 5, ECHO GPIO 6 via divider)
    python3 bench.py temp        MCP9808 temperature, 10 readings                       (I2C: SDA GPIO 2, SCL GPIO 3, 0x18)
    python3 bench.py light       red LED on for 3 s, then off                            (GPIO 16 -> 220 ohm -> LED)
    python3 bench.py heater      heating pad ON for 5 s, then OFF                       (GPIO 18 -> MOSFET gate)
    python3 bench.py tempctl     all three together, real rules; Ctrl+C to stop
    python3 bench.py cup         boba-station HC-SR04 live distance for 15 s            (TRIG GPIO 4, ECHO GPIO 17 via divider)
    python3 bench.py pump        the drink pump for PUMP_SECONDS                        (GPIO 7 -> 1k -> IRL640A gate)
    python3 bench.py turntable   one quarter turn                                      (DRV8833 AIN1 23, AIN2 27, BIN1 22, BIN2 26)
    python3 bench.py guided      turntable turn that stops when the cup reaches the boba station
    python3 bench.py boba        boba dispenser: one serving (BOBA_STEPS steps)  (DRV8833 AIN1 20, AIN2 21, BIN1 24, BIN2 25)
    python3 bench.py claw        arm claw servo: open, then closed                      (GPIO 12)
    python3 bench.py arm         one claw delivery (same as python3 arm_test.py)        (MCP GPA0-GPB3 + GPIO 12)

Distances, steps and pump times come from settings.py; pins from pins.py.
Every test switches its part off again at the end, even after Ctrl+C.
"""
import sys
import time

import RPi.GPIO as GPIO

import pins
import settings


def setup():
    GPIO.setwarnings(False)
    GPIO.setmode(GPIO.BCM)


def test_range(seconds=10):
    from hardware.gpio_devices import DistanceSensor

    setup()
    sensor = DistanceSensor(pins.WAKE_TRIG, pins.WAKE_ECHO)
    try:
        end = time.time() + seconds
        while time.time() < end:
            d = sensor.distance_m()
            if d is None:
                print("no echo")
            else:
                tag = "CARD TAP" if d < settings.TAP_DISTANCE_M else \
                      "someone there" if d < settings.WAKE_DISTANCE_M else ""
                print(f"{d * 100:6.1f} cm  {tag}")
            time.sleep(settings.RANGE_PERIOD_S)
    finally:
        GPIO.cleanup()


def test_temp():
    from hardware.i2c_bus import I2cBus
    from hardware.temperature_sensor import Mcp9808Sensor

    sensor = Mcp9808Sensor(I2cBus(), pins.MCP9808_ADDR)
    for _ in range(10):
        print(f"{sensor.read_f():.2f} F")
        time.sleep(1)


def test_light():
    from hardware.gpio_devices import OutputPin

    setup()
    led = OutputPin(pins.TEMP_LED)
    try:
        print("LED on")
        led.on()
        time.sleep(3)
    finally:
        led.off()
        print("LED off")
        GPIO.cleanup()


def test_heater(seconds=5):
    from hardware.gpio_devices import Heater

    setup()
    heater = Heater(pins.HEATER, pins.HEATER_ACTIVE_HIGH)
    try:
        print(f"Heater ON for {seconds} s")
        heater.on()
        time.sleep(seconds)
    finally:
        heater.off()
        print("Heater OFF")
        GPIO.cleanup()


def test_tempctl():
    from control.temperature_monitor import TemperatureMonitor
    from hardware.gpio_devices import Heater, OutputPin
    from hardware.i2c_bus import I2cBus
    from hardware.temperature_sensor import Mcp9808Sensor

    setup()
    heater = Heater(pins.HEATER, pins.HEATER_ACTIVE_HIGH)
    light = OutputPin(pins.TEMP_LED)
    sensor = Mcp9808Sensor(I2cBus(), pins.MCP9808_ADDR)
    monitor = TemperatureMonitor(heater, light, settings.COLD_F, settings.SERVE_F, settings.HEAT_OFF_F,
                                 settings.ROOM_F)
    try:
        while True:
            r = monitor.update(sensor.read_f(), time.monotonic())
            wait = "" if r.minutes_left is None else f"  ready in ~{r.minutes_left} min"
            led = "ON" if r.temp_f >= settings.ROOM_F else "off"
            print(f"{r.temp_f:5.1f} F  LED {led:<3}  heater {'ON' if r.heater_on else 'off'}{wait}")
            time.sleep(settings.TEMP_PERIOD_S)
    except KeyboardInterrupt:
        pass
    finally:
        heater.off()
        light.off()
        GPIO.cleanup()


def test_turntable():
    from hardware.gpio_devices import Stepper

    setup()
    stepper = Stepper(pins.STEPPER_PINS)
    try:
        print(f"Quarter turn: {stepper.rotate_quarter()}")
    finally:
        stepper.release()
        GPIO.cleanup()


def test_guided():
    from control.guided_turn import GuidedTurn
    from hardware.gpio_devices import DistanceSensor, Stepper

    setup()
    stepper = Stepper(pins.STEPPER_PINS)
    sensor = DistanceSensor(pins.CUP_TRIG, pins.CUP_ECHO)

    class Logged:
        """Prints every ping so you can see where the cup shows up."""
        def distance_m(self):
            d = sensor.distance_m()
            print("  ping:", "no echo" if d is None else f"{d * 100:.1f} cm")
            return d

    turn = GuidedTurn(stepper, Logged(), settings.CUP_TARGET_M, settings.CUP_TOLERANCE_M,
                      fast_steps=settings.TURN_FAST_STEPS, max_steps=settings.TURN_MAX_STEPS,
                      readings=settings.CUP_READINGS, creep_delay_s=settings.TURN_CREEP_S,
                      extra_steps=settings.TURN_EXTRA_STEPS)
    try:
        turn.rotate_quarter()
    finally:
        stepper.release()
        GPIO.cleanup()
        print(f"Steps this turn: {turn.last_steps} (50 = 90 degrees)")


def test_boba():
    from hardware.gpio_devices import Stepper

    setup()
    boba = Stepper(pins.BOBA_PINS, steps=settings.BOBA_STEPS, rpm=settings.BOBA_RPM)
    try:
        print(f"Boba dispenser, {settings.BOBA_STEPS} steps: {boba.move()}")
    finally:
        boba.release()
        GPIO.cleanup()


def test_cup(seconds=15):
    from hardware.gpio_devices import DistanceSensor

    setup()
    sensor = DistanceSensor(pins.CUP_TRIG, pins.CUP_ECHO)
    low, high = settings.CUP_TARGET_M - settings.CUP_TOLERANCE_M, settings.CUP_TARGET_M + settings.CUP_TOLERANCE_M
    print("Put a cup at the boba station.")
    print(f"Cup counts as in place between {low * 100:.1f} and {high * 100:.1f} cm (CUP_TARGET_M, CUP_TOLERANCE_M)")
    try:
        end = time.time() + seconds
        while time.time() < end:
            d = sensor.distance_m()
            if d is None:
                print("no echo")
            else:
                tag = "IN PLACE" if low <= d <= high else ("too close" if d < low else "too far")
                print(f"{d * 100:6.1f} cm  {tag}")
            time.sleep(0.06)
    finally:
        GPIO.cleanup()


def test_pump():
    from hardware.gpio_devices import OutputPin
    from hardware.pumps import Pump

    setup()
    output = OutputPin(pins.PUMP)
    try:
        print(f"Pump (GPIO {pins.PUMP}) ON for {settings.PUMP_SECONDS} s")
        Pump("pump", output, settings.PUMP_SECONDS).move()
    finally:
        output.off()
        print("Pump OFF")
        GPIO.cleanup()


def test_claw():
    from hardware.arm import GRIP_CLOSED, GRIP_OPEN, Arm

    setup()
    GPIO.setup(pins.ARM_SERVO, GPIO.OUT)
    servo = GPIO.PWM(pins.ARM_SERVO, 50)
    try:
        servo.start(Arm._duty(GRIP_CLOSED))
        time.sleep(1)
        print("Open")
        servo.ChangeDutyCycle(Arm._duty(GRIP_OPEN))
        time.sleep(1.5)
        print("Closed")
        servo.ChangeDutyCycle(Arm._duty(GRIP_CLOSED))
        time.sleep(1.5)
    finally:
        servo.stop()
        GPIO.cleanup()


def test_arm():
    import arm_test
    arm_test.main()


if __name__ == "__main__":
    tests = {
        "range": test_range,
        "temp": test_temp,
        "light": test_light,
        "heater": test_heater,
        "tempctl": test_tempctl,
        "turntable": test_turntable,
        "guided": test_guided,
        "boba": test_boba,
        "cup": test_cup,
        "pump": test_pump,
        "pump1": test_pump,    # old name
        "claw": test_claw,
        "arm": test_arm,
    }
    if len(sys.argv) != 2 or sys.argv[1] not in tests:
        print(__doc__)
        sys.exit(1)
    # Parts each test uses, so a blank or clashing pin stops it before anything is switched on.
    needs = {"range": ["range"], "temp": ["temp"], "light": ["temp"], "heater": ["temp"], "tempctl": ["temp"],
             "turntable": ["turntable"], "guided": ["turntable", "cup"], "boba": ["boba"], "cup": ["cup"],
             "pump": ["pump"], "pump1": ["pump"], "claw": ["arm"], "arm": ["arm"]}
    try:
        pins.require_valid_layout(needs[sys.argv[1]])
    except pins.PinLayoutError as exc:
        sys.exit(f"Pin layout problem: {exc}")
    tests[sys.argv[1]]()
