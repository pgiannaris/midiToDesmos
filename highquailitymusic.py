import tkinter as tk
from tkinter import filedialog
import pyperclip
import mido  # pip install mido

# ============================================
# CONFIG & STATE
# ============================================

CELL = 24
MIDI_A4 = 69 
VELOCITY_THRESHOLD = 15 

notes = set() 
scroll_x, scroll_y = 0, 0
dragging, erase_mode = False, False
current_ms_per_note = 125
detected_bpm = 120

NOTE_NAMES = ["A","A#","B","C","C#","D","D#","E","F","F#","G","G#"]

def note_name(semitone):
    octave = 4 + ((semitone + 9) // 12)
    return f"{NOTE_NAMES[semitone % 12]}{octave}"

# ============================================
# LOGIC
# ============================================

def load_midi():
    global notes, scroll_x, current_ms_per_note, detected_bpm
    file_path = filedialog.askopenfilename(filetypes=[("MIDI files", "*.mid *.midi")])
    if not file_path: return

    mid = mido.MidiFile(file_path)
    new_notes = set()
    t_shift = int(transpose_entry.get() or 0)
    
    res_ticks = mid.ticks_per_beat / 8 
    
    tempo = 500000 
    for track in mid.tracks:
        for msg in track:
            if msg.type == 'set_tempo':
                tempo = msg.tempo
                break

    for track in mid.tracks:
        absolute_tick = 0
        active_notes = {}

        for msg in track:
            absolute_tick += msg.time
            if msg.type == 'note_on' and msg.velocity > VELOCITY_THRESHOLD:
                active_notes[msg.note] = absolute_tick
            elif (msg.type == 'note_off') or (msg.type == 'note_on' and msg.velocity == 0):
                if msg.note in active_notes:
                    start_tick = active_notes.pop(msg.note)
                    start_grid = int(round(start_tick / res_ticks))
                    end_grid = int(round(absolute_tick / res_ticks))
                    
                    for x in range(start_grid, end_grid):
                        if x < end_grid - 1 or start_grid == end_grid - 1:
                            new_notes.add((x, (msg.note - MIDI_A4) + t_shift))

    if new_notes:
        notes = new_notes
        scroll_x = min(n[0] for n in notes)
        detected_bpm = int(60000000/tempo)
        current_ms_per_note = (tempo / 1000) / 8 
        status_label.config(text=f"BPM: {detected_bpm} | {len(notes)} Notes")
        draw()

def export():
    if not notes: return
    
    # SCAN FOR OPTIMAL VOICES
    min_x, max_x = min(n[0] for n in notes), max(n[0] for n in notes)
    columns = {}
    for x, y in notes:
        columns.setdefault(x, []).append(y)
    
    required_voices = max(len(v) for v in columns.values()) if columns else 0
    num_steps = max_x - min_x + 1
    mult = float(tempo_entry.get() or 1.0)
    total_duration_ms = (num_steps * current_ms_per_note) / mult

    voices = [[] for _ in range(required_voices)]
    for x in range(min_x, max_x + 1):
        chord = sorted(columns.get(x, []))
        for v in range(required_voices):
            voices[v].append(chord[v] if v < len(chord) else None)

    # GENERATE COMPACT JS
    js = [
        "Calc.setState(''); let state = Calc.getState(); let exprs = state.expressions.list;",
        "exprs.push({type:'expression', latex:String.raw`f_{n}(x)=440\\cdot2^{x/12}`, hidden:true});",
        f"exprs.push({{type:'expression', latex:String.raw`t=1`, slider:{{min:'1', max:'{num_steps}', step:'1', animationPeriod:{int(total_duration_ms)}}}}});"
    ]
    
    colors = ["#3a86ff","#ff006e","#8338ec","#fb5607","#ffbe0b","#00f5d4"]
    for i, v in enumerate(voices):
        arr = [f"f_{{n}}({p})" if p is not None else "0" for p in v]
        c = colors[i % len(colors)]
        js.append(f"exprs.push({{type:'expression', color:'{c}', latex:String.raw`L_{{{i+1}}}=[{','.join(arr)}]` }});")
        # Removed the 'sine' string parameter. Desmos uses default waveform.
        js.append(f"exprs.push({{type:'expression', color:'{c}', latex:String.raw`\\operatorname{{tone}}(L_{{{i+1}}}[t], 0.2)` }});")

    js.append("Calc.setState(state);")
    pyperclip.copy("\n".join(js))
    print(f"Exported {required_voices} voices without waveform tags.")

# ============================================
# UI
# ============================================

root = tk.Tk()
root.title("Desmos MIDI Optimized")
root.geometry("900x500")
root.configure(bg="#1e1e1e")

canvas = tk.Canvas(root, bg="#121212", highlightthickness=0)
canvas.pack(fill="both", expand=True)

def draw():
    canvas.delete("all")
    w, h = canvas.winfo_width(), canvas.winfo_height()
    start_x, start_y = scroll_x, scroll_y
    cols, rows = w // CELL + 2, h // CELL + 2
    
    for cx in range(cols):
        for cy in range(rows):
            x, y = cx + start_x, -(cy + start_y)
            fill = "#3a86ff" if (x, y) in notes else "#1a1a1a"
            canvas.create_rectangle(cx*CELL, cy*CELL, (cx+1)*CELL, (cy+1)*CELL, fill=fill, outline="#222")

    for cy in range(rows):
        y = -(cy + start_y)
        canvas.create_text(5, cy * CELL + CELL / 2, anchor="w", fill="#555", text=note_name(y), font=("Arial", 8))

def apply_transpose():
    global notes
    try:
        shift = int(transpose_entry.get() or 0)
        notes = {(x, y + shift) for (x, y) in notes}
        draw()
    except: pass

canvas.bind("<Button-1>", lambda e: [globals().update(dragging=True, erase_mode=((int(e.x//CELL+scroll_x), int(-(e.y//CELL+scroll_y))) in notes))])
canvas.bind("<B1-Motion>", lambda e: [notes.discard((int(e.x//CELL+scroll_x), int(-(e.y//CELL+scroll_y)))) if erase_mode else notes.add((int(e.x//CELL+scroll_x), int(-(e.y//CELL+scroll_y)))), draw()])
canvas.bind("<ButtonRelease-1>", lambda e: globals().update(dragging=False))
canvas.bind_all("<MouseWheel>", lambda e: [globals().update(scroll_y=scroll_y + (-1 if e.delta > 0 else 1)), draw()])
canvas.bind_all("<Shift-MouseWheel>", lambda e: [globals().update(scroll_x=scroll_x + (1 if e.delta < 0 else -1)), draw()])

toolbar = tk.Frame(root, bg="#2a2a2a", padx=10, pady=5)
toolbar.pack(fill="x")
tk.Button(toolbar, text="LOAD MIDI", command=load_midi, bg="#444", fg="white", relief="flat").pack(side="left")
status_label = tk.Label(toolbar, text="Ready", bg="#2a2a2a", fg="#00f5d4", font=("Arial", 9, "bold")); status_label.pack(side="left", padx=15)
tk.Label(toolbar, text="Transpose:", bg="#2a2a2a", fg="white").pack(side="left")
transpose_entry = tk.Entry(toolbar, width=4, bg="#111", fg="white", relief="flat"); transpose_entry.insert(0, "0"); transpose_entry.pack(side="left", padx=5)
tk.Button(toolbar, text="Shift", command=apply_transpose, bg="#555", fg="white", relief="flat").pack(side="left")
tk.Label(toolbar, text="Speed Mult:", bg="#2a2a2a", fg="white").pack(side="left", padx=(15,0))
tempo_entry = tk.Entry(toolbar, width=4, bg="#111", fg="white", relief="flat"); tempo_entry.insert(0, "1.0"); tempo_entry.pack(side="left", padx=5)
tk.Button(toolbar, text="EXPORT", command=export, bg="#3a86ff", fg="white", font=("Arial", 9, "bold"), relief="flat").pack(side="right")

root.update(); draw(); root.mainloop()