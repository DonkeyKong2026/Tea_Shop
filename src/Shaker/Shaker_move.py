import time
import RPi.GPIO as GPIO

SERVO = 18
GPIO.setmode(GPIO.BCM)
GPIO.setup(SERVO, GPIO.OUT)

pwm = GPIO.PWM(SERVO, 50)  # 50 Hz

try:
    pwm.start(7.5)          # Start at center (90)
    time.sleep(1)

    pwm.ChangeDutyCycle(12.0)  # Move approximately 80 clockwise
    time.sleep(2)              # Hold for 2 seconds

    pwm.ChangeDutyCycle(7.5)   # Return to center
    time.sleep(1)

finally:
    pwm.stop()
    GPIO.cleanup()