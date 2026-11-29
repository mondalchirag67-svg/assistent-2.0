from datetime import date
import datetime
import os
import random
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from Data.dlg_data.dlg import good_afternoon_dlg, good_evening_dlg, good_morning_dlg, good_night_dlg
from head.TexttoSpeech import speak

today = date.today()
formatted_date = today.strftime("%d %b %y")


def make_wish():
    nowx = datetime.datetime.now()
    current_hour = nowx.hour

    if 5 <= current_hour < 12:
        speak(random.choice(good_morning_dlg))
    elif 12 <= current_hour < 17:
        speak(random.choice(good_afternoon_dlg))
    elif 17 <= current_hour < 21:
        speak(random.choice(good_evening_dlg))
    else:
        speak(random.choice(good_night_dlg))


if __name__ == "__main__":
    make_wish()