# test_academic_voice.py


import sys
import os

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from head.academic_solver import answer_academic_question
from head.language_manager import process_input_speech, translate_response

test_queries = [
    # 1. Computer Science & Programming
    ("what is the time complexity of quicksort", "DSA"),
    ("explain deadlock conditions in os", "Operating Systems"),
    ("what are acid properties in dbms", "DBMS"),
    ("difference between tcp and udp", "Computer Networks"),
    ("what is the python gil", "Python"),
    ("what is polymorphism in java", "Java"),
    ("what is memory allocation in c", "C"),
    ("what is a binary search tree", "DSA"),
    ("what is virtual memory", "Operating Systems"),
    
    # 2. Advanced Calculus (SymPy)
    ("derivative of 3*x^2 + 5*x", "Calculus"),
    ("what is the integral of 2*x dx", "Calculus"),
    ("limit of (x^2 - 1)/(x - 1) as x approaches 1", "Calculus"),
    
    # 3. Discrete Mathematics (SymPy)
    ("what is 10 choose 3", "Discrete Mathematics"),
    ("what is 6 factorial", "Discrete Mathematics"),
    ("what is the gcd of 48 and 180", "Discrete Mathematics"),
    ("what is the lcm of 12 and 18", "Discrete Mathematics"),
    ("5 permute 2", "Discrete Mathematics"),
    ("is 97 a prime number", "Discrete Mathematics"),
    
    # 4. Sciences & General Knowledge
    ("what is the capital of france", "General Knowledge"),
    ("what is newtons second law", "Physics"),
    ("what is photosynthesis", "Biology"),
    
    # 5. Multilingual Query (Hindi -> English intent -> Solve -> Hindi output)
    ("quicksort ki time complexity kya hai", "DSA"),
]

print("=" * 80)
print("JARVIS ACADEMIC & UNIVERSAL KNOWLEDGE VERIFICATION SUITE")
print("=" * 80)

passed = 0
total = len(test_queries)

for query, expected_domain in test_queries:
    # Multilingual translation test
    eng_cmd, lang, _ = process_input_speech(query)
    ans_text, category, conf = answer_academic_question(eng_cmd)
    
    if ans_text and conf >= 0.60:
        translated = translate_response(ans_text, lang)
        print(f"PASS [{expected_domain}] Input: '{query}'")
        print(f"     Detected Lang: {lang} | Category: {category} (conf={conf:.2f})")
        print(f"     Preview (EN): {ans_text[:75]}...")
        if lang != "en":
            print(f"     Preview ({lang}): {translated[:75]}...")
        passed += 1
    else:
        print(f"FAIL [{expected_domain}] Input: '{query}' -> No answer (conf={conf:.2f})")

# 6. Action Command Non-Interference Check
print("-" * 80)
print("TESTING ACTION COMMAND NON-INTERFERENCE:")
action_cmds = [
    "open notepad",
    "play believer",
    "pause video",
    "skip ad",
    "close tab",
    "volume up"
]

action_passed = 0
for act in action_cmds:
    ans, cat, conf = answer_academic_question(act)
    if ans is None or cat == "ActionCommand" or conf < 0.50:
        print(f"PASS Action command correctly untouched: '{act}' -> Category={cat}, Conf={conf}")
        action_passed += 1
    else:
        print(f"FAIL Action command wrongly hijacked: '{act}' -> Answered: {ans[:40]}")

print("=" * 80)
print(f"Academic Queries Pass Rate: {passed}/{total} ({passed/total*100:.1f}%)")
print(f"Action Guard Pass Rate:     {action_passed}/{len(action_cmds)} ({action_passed/len(action_cmds)*100:.1f}%)")
print("=" * 80)

if passed == total and action_passed == len(action_cmds):
    print("ALL TESTS PASSED WITH 100% SUCCESS!")
    sys.exit(0)
else:
    sys.exit(1)

