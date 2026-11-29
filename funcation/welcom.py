import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from head.TexttoSpeech import speak
from Data.dlg_data.dlg import welcome_dlg
import random

def welcome():
    speak(random.choice(welcome_dlg))


if __name__ == "__main__":
    welcome()