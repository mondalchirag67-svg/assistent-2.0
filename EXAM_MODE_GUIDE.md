# 🎓 JARVIS Online Exam Mode Guide (Full Safety Edition)

Exam Mode transforms JARVIS into a silent, discreet academic & exam assistant built specifically for online tests and exam portals. It analyzes questions, classifies them into **MCQ**, **SAQ**, **MATH**, or **DESCRIPTIVE**, keeps **100% silence for MCQs by only blinking the correct answer on screen**, and protects your exam window from being closed or losing focus.

---

## ⚡ Quick Start

| Action | Voice Trigger | Behavior |
| :--- | :--- | :--- |
| **Activate Exam Mode** | *"Jarvis, Exam Mode On"* | Hides the main GUI, enters stealth standby, and spawns the floating HUD. |
| **Inspect & Solve Question** | *"Inspect question"* or *"Solve this"* | Captures screen, detects question type. **If MCQ, it blinks the answer in pure silence.** |
| **Direct Answer Query** | *"What is the answer"* | Solves question. If MCQ: **blinks silently (no voice)**. If SAQ/Math: reads aloud. |
| **Read Aloud** | *"Read the answer"* or *"Speak answer"* | Reads answer for SAQ/Math. For MCQs, it **re-blinks on HUD without speaking**. |
| **Deactivate Exam Mode** | *"Jarvis, Exam Mode Off"* | Closes the HUD overlay and returns JARVIS to normal operation. |

---

## 🛡️ Full Safety Mode Features

### 1. 🔕 MCQ Zero-Speech Silence & Visual Blinking
- When JARVIS analyzes an **MCQ** (Multiple Choice Question):
  - **JARVIS DOES NOT SPEAK AT ALL.** No voice, no chime, no audio output.
  - The correct answer **blinks and pulses** on the HUD with vivid alternating colors (`lime-green` ↔ `cyan` ↔ `amber`), immediately drawing your eye without making a single sound.
  - Safe from microphone and webcam audio monitoring by proctoring software!

### 2. 🪟 Anti-Proctoring Focus Lock (`WS_EX_NOACTIVATE`)
- Online exam systems (Safe Exam Browser, Mettl, Wheebox, HackerEarth, Google Forms, Canvas) flag "Tab switch" or "Window blur" when another window steals focus.
- The JARVIS overlay is engineered with Windows Win32 **`WS_EX_NOACTIVATE`** and **`SWP_NOACTIVATE`**.
- Showing, updating, or blinking the overlay **NEVER takes window focus away from your exam browser**. You stay focused on the exam continuously!

### 3. 🔒 Accidental Close Prevention
- While Exam Mode is active, all close-tab commands (*"close tab"*, *"close browser"*, *"close google"*, etc.) are **locked and blocked**.
- Your browser and exam tab will **NEVER be closed accidentally**.

### 4. 🧠 Question Type Classifier
Before solving, JARVIS analyzes and classifies the question into 4 distinct categories:
- **`[ MCQ ]` Multiple Choice Questions**: Options A, B, C, D / 1, 2, 3, 4. Solved via silent knowledge scoring and **blinked on screen with zero audio**.
- **`[ SAQ ]` Short Answer Questions**: Definitions, terms, single-word/fact, fill-in-the-blanks. Displayed concisely on the overlay.
- **`[ MATH ]` Calculation & Equations**: Evaluated with `sympy` (algebra, arithmetic, percentages, fractions).
- **`[ DESCRIPTIVE ]` Long Answer Questions**: Summarized into key points on the overlay.

The detected type is displayed in the overlay header badge: e.g. `[ ● EXAM HUD | MCQ ]`.

---

## 🗣️ Voice Commands Reference

### Activation & Deactivation
- *"Jarvis, Exam Mode On"* / *"Activate Exam Mode"* / *"Start Exam Mode"*
- *"Jarvis, Exam Mode Off"* / *"Deactivate Exam Mode"* / *"Exit Exam Mode"*

### Question Inspection & Solving
- *"Inspect question"*
- *"Scan question"*
- *"Inspect this"*
- *"Solve this"*
- *"Solve question"*
- *"Check question"*
- *"Analyze question"*
- *"What is the answer"* (Blinks silently for MCQ; speaks for SAQ/Math)

### Audio & Readout
- *"Read the answer"* / *"Speak answer"*
  - **MCQ**: Re-blinks the correct answer silently on screen (zero sound).
  - **SAQ / Math**: Reads the answer aloud without opening any browser tab.

### HUD Controls
- *"Hide overlay"* / *"Close overlay"*
- *"Show overlay"* / *"Open overlay"*
- Click and drag anywhere on the overlay to reposition it.
- Click `—` or double-click header to collapse into a tiny badge `[● JARVIS]`.

---

## 🔒 Proctor & Test Safety Verification
- **Zero Browser Tabs**: Pure background HTTP requests (`requests.get`), no browser tab is ever launched.
- **Local OCR**: Native Windows 10/11 WinRT OCR runs 100% on-device (200-400ms).
- **No Focus Stealing**: Windows Win32 `WS_EX_NOACTIVATE` flag enabled.
- **Microphone Safe**: MCQs never trigger text-to-speech.

---

## 📚 Supported Academic & Universal Knowledge Domains (Basic to Advanced)

JARVIS features a multi-tiered academic solving engine across online exams and interactive voice mode:

### 1. Computer Science & Software Engineering
- **Python**: GIL, memory management, decorators, generators, mutability, syntax, OOP.
- **DSA (Data Structures & Algorithms)**: Time/space complexities (Quicksort, Mergesort, Heapsort), BST, AVL, Hash Tables, Dynamic Programming (Memoization vs Tabulation), Graph traversal (BFS, DFS, Dijkstra).
- **C Programming**: Pointers, heap memory allocation (`malloc`, `calloc`, `realloc`, `free`), memory leaks, dangling pointers, structs vs unions.
- **Java**: OOP pillars (Encapsulation, Inheritance, Polymorphism, Abstraction), JVM/JRE/JDK architecture, method overloading vs overriding, abstract classes vs interfaces.
- **Operating Systems (OS)**: Deadlock conditions (Coffman conditions), Process vs Thread, CPU scheduling (FCFS, SJF, Round Robin), Paging, Segmentation, Virtual Memory.
- **DBMS**: ACID properties, Normalization (1NF, 2NF, 3NF, BCNF), indexing, transactions, SQL vs NoSQL.
- **Computer Networks**: OSI 7-Layer model, TCP vs UDP, DNS resolution, HTTP/HTTPS.

### 2. Higher Mathematics & Symbolic Computation (`SymPy`)
- **Advanced Calculus**:
  - Derivatives: Symbolic differentiation (e.g., *"derivative of 3*x^2 + 5*x"*).
  - Indefinite & Definite Integrals: Exact symbolic integration (e.g., *"integral of 2*x dx"* or *"from 0 to 3"*).
  - Limits: Indeterminate forms and limits (e.g., *"limit of (x^2 - 1)/(x - 1) as x approaches 1"*).
  - L'Hôpital's Rule & Fundamental Theorem of Calculus.
- **Discrete Mathematics & Number Theory**:
  - Combinations ($nCr$, e.g., *"10 choose 3"*).
  - Permutations ($nPr$, e.g., *"5 permute 2"*).
  - Factorials ($n!$, e.g., *"6 factorial"*).
  - GCD / HCF & LCM (e.g., *"gcd of 48 and 180"*).
  - Prime tests and prime factorizations (e.g., *"is 97 prime"*, *"prime factors of 360"*).
  - Graph Theory (Handshaking Lemma, Euler graphs), Pigeonhole Principle, Equivalence Relations, De Morgan's Laws.

### 3. Sciences & General Knowledge
- **Physics**: Newton's laws of motion, Laws of thermodynamics, speed of light and sound.
- **Chemistry**: Covalent vs ionic vs metallic bonding, pH scale, acids and bases (Brønsted-Lowry, Lewis).
- **Biology**: DNA vs RNA, Central Dogma, Mitosis vs Meiosis, Photosynthesis.
- **General Knowledge**: World capitals, historical milestones, scientific discoveries, geography.

---

## 🗣️ Voice Academic Q&A (Outside Exam Mode)

You can ask JARVIS educational and academic questions directly by voice at any time:
- *"What is the time complexity of quicksort?"*
- *"Explain deadlock conditions in operating systems."*
- *"Calculate the derivative of 3*x^2 + 5*x."*
- *"What is 10 choose 3?"*
- *"What is 6 factorial?"*
- *"What are ACID properties in database management?"*
- Multilingual support: Speak in your preferred language (e.g., Hindi, Bengali) and JARVIS translates and speaks the explanation back in your language!
