import asyncio
import logging
import os
import re
import shutil
import threading
import uuid
from collections import Counter
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, scrolledtext
    from tkinter import ttk
except ImportError:
    tk = None
    filedialog = None
    messagebox = None
    scrolledtext = None
    ttk = None

import chess
import chess.pgn
import chess.engine
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch


# ============================================================
# CONFIGURATION
# ============================================================

STOCKFISH_PATH = os.environ.get(
    "STOCKFISH_PATH",
    r"C:\Users\addiss01\OneDrive - BBC\Desktop\PVM code\stockfish\stockfish-windows-x86-64-universal.exe"
)

if not os.path.exists(STOCKFISH_PATH):
    raise FileNotFoundError(
        f"Stockfish not found:\n{STOCKFISH_PATH}"
    )

DEPTH = 12
OUTPUT_FOLDER = os.environ.get(
    "OUTPUT_FOLDER",
    r"C:\Users\addiss01\OneDrive - BBC\Desktop\PVM code\Output"
)
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


# ============================================================
# EVALUATION HELPERS
# ============================================================

def format_score(score):
    pov_score = score.pov(chess.WHITE)

    if pov_score.is_mate():
        mate = pov_score.mate()

        if mate is None:
            return "N/A"

        return "+10" if mate > 0 else "-10"

    cp = pov_score.score()

    if cp is None:
        return "N/A"

    evaluation = cp / 100

    if evaluation >= 10:
        return "+10"

    if evaluation <= -10:
        return "-10"

    return f"{evaluation:.2f}"


def eval_to_cp(score, turn):
    pov = score.pov(turn)

    if pov.is_mate():

        mate = pov.mate()

        if mate is None:
            return 0

        if mate > 0:
            return 100000 - abs(mate)

        return -100000 + abs(mate)

    cp = pov.score()

    return cp if cp is not None else 0

def eval_bucket(eval_string):
    """
    Classify an evaluation as:
        "+" : > +1.0
        "." : between -1.0 and +1.0
        "-" : < -1.0
    """

    if eval_string.startswith("Mate"):
        try:
            mate_value = int(eval_string.split()[-1])

            if mate_value > 0:
                return "+"

            return "-"

        except Exception:
            return "."

    try:
        value = float(eval_string)

        if value > 1.0:
            return "+"

        if value < -1.0:
            return "-"

        return "."

    except Exception:
        return "."


def mode_eval_class(best_moves):
    """
    Returns the modal evaluation class of all displayed
    candidate moves.
    """

    buckets = []

    for move in best_moves:
        buckets.append(
            eval_bucket(move["eval"])
        )

    if not buckets:
        return "."

    counts = Counter(buckets)

    priority = {
        "+": 2,
        ".": 1,
        "-": 0
    }

    return max(
        counts.items(),
        key=lambda item: (
            item[1],
            priority[item[0]]
        )
    )[0]

def eval_to_cp(score, turn):
    """
    Convert evaluation to centipawns for comparison.
    """

    pov = score.pov(turn)

    if pov.is_mate():

        mate = pov.mate()

        if mate is None:
            return 0

        if mate > 0:
            return 100000 - abs(mate)

        return -100000 + abs(mate)

    cp = pov.score()

    return cp if cp is not None else 0


# ============================================================
# STOCKFISH ANALYSIS
# ============================================================

def analyse_position(engine, board, depth=12, multipv=6):

    info = engine.analyse(
        board,
        chess.engine.Limit(depth=depth),
        multipv=multipv
    )

    results = []

    for item in info:

        if "pv" not in item:
            continue

        move = item["pv"][0]

        results.append({
            "move": board.san(move),
            "uci": move.uci(),
            "eval": format_score(item["score"]),
            "score_cp": eval_to_cp(item["score"], board.turn)
        })

    return results


def count_big_eval_drops(
        engine,
        board,
        depth,
        multipv,
        threshold=50):
    """
    Counts moves that are at least 0.5 pawns worse than the best move.
    Differences of at least 1.0 pawn count as two bad moves.
    Evaluation scores are capped at +/-10 pawns before comparison.
    """

    info = engine.analyse(
        board,
        chess.engine.Limit(depth=depth),
        multipv=multipv
    )

    if not info:
        return 0

    best_score = max(
        -1000,
        min(
            1000,
            eval_to_cp(info[0]["score"], board.turn)
        )
    )

    count = 0

    for entry in info[1:]:

        score = max(
            -1000,
            min(
                1000,
                eval_to_cp(entry["score"], board.turn)
            )
        )

        difference = best_score - score

        if difference >= 100:
            count += 2
        elif difference >= threshold:
            count += 1

    return count


def save_pvm_plot(pvm_only_output, plot_file):

    pvm_values_by_move = {}
    tactical_values_by_move = {}
    mode_eval_x = []
    mode_eval_y = []
    white_mode_x = []
    white_mode_y = []
    black_mode_x = []
    black_mode_y = []
    mode_class_scores = {
        "+": 1,
        ".": 0,
        "-": -1
    }

    for move_number, color, value in pvm_only_output:
        tactical = value.endswith("(T)")
        base_value = value[:-3] if tactical else value
        count = int(base_value[:-1])
        mode_class = base_value[-1]
        pvm_values_by_move.setdefault(
            move_number,
            {}
        )[color] = count
        tactical_values_by_move.setdefault(
            move_number,
            {}
        )[color] = tactical

        x_position = (
            move_number - 0.2
            if color == "White"
            else move_number + 0.2
        )
        class_score = mode_class_scores[mode_class]
        mode_eval_x.append(x_position)
        mode_eval_y.append(class_score)

        if color == "White":
            white_mode_x.append(x_position)
            white_mode_y.append(class_score)
        else:
            black_mode_x.append(x_position)
            black_mode_y.append(class_score)

    move_numbers = sorted(pvm_values_by_move)
    white_moves = [
        move_number
        for move_number in move_numbers
        if "White" in pvm_values_by_move[move_number]
    ]
    white_scores = [
        pvm_values_by_move[move_number]["White"]
        for move_number in white_moves
    ]
    black_moves = [
        move_number
        for move_number in move_numbers
        if "Black" in pvm_values_by_move[move_number]
    ]
    black_scores = [
        -pvm_values_by_move[move_number]["Black"]
        for move_number in black_moves
    ]

    figure_width = max(
        12,
        min(30, len(move_numbers) * 0.28)
    )
    figure, score_axis = plt.subplots(
        figsize=(figure_width, 6)
    )

    white_normal_moves = []
    white_normal_scores = []
    white_tactical_moves = []
    white_tactical_scores = []
    black_normal_moves = []
    black_normal_scores = []
    black_tactical_moves = []
    black_tactical_scores = []

    for move_number in white_moves:
        if tactical_values_by_move[move_number].get("White", False):
            white_tactical_moves.append(move_number - 0.2)
            white_tactical_scores.append(
                pvm_values_by_move[move_number]["White"]
            )
        else:
            white_normal_moves.append(move_number - 0.2)
            white_normal_scores.append(
                pvm_values_by_move[move_number]["White"]
            )

    for move_number in black_moves:
        if tactical_values_by_move[move_number].get("Black", False):
            black_tactical_moves.append(move_number + 0.2)
            black_tactical_scores.append(
                -pvm_values_by_move[move_number]["Black"]
            )
        else:
            black_normal_moves.append(move_number + 0.2)
            black_normal_scores.append(
                -pvm_values_by_move[move_number]["Black"]
            )

    score_axis.bar(
        white_normal_moves,
        white_normal_scores,
        width=0.36,
        color="#3478bf",
        label="White PVM"
    )
    score_axis.bar(
        white_tactical_moves,
        white_tactical_scores,
        width=0.36,
        color="#91b5d8",
        label="_nolegend_"
    )
    score_axis.bar(
        black_normal_moves,
        black_normal_scores,
        width=0.36,
        color="#d45a5a",
        label="Black PVM"
    )
    score_axis.bar(
        black_tactical_moves,
        black_tactical_scores,
        width=0.36,
        color="#e6a0a0",
        label="_nolegend_"
    )
    score_axis.axhline(
        0,
        color="black",
        linewidth=0.8
    )
    score_axis.set_xlabel("Move number")
    score_axis.set_ylabel("PVM score")
    score_axis.set_title("PVM Scores and Mode Evaluation")
    score_axis.set_xticks(move_numbers)
    score_axis.set_xticklabels(
        [f"{move_number}." for move_number in move_numbers],
        fontsize=8
    )
    score_axis.grid(
        axis="y",
        alpha=0.25
    )
    score_axis.grid(
        axis="x",
        linestyle=":",
        linewidth=0.7,
        color="#888888",
        alpha=0.35
    )

    mode_axis = score_axis.twinx()
    mode_axis.plot(
        mode_eval_x,
        mode_eval_y,
        color="#6a3d9a",
        linewidth=1.5,
        label="Mode evaluation"
    )
    mode_axis.scatter(
        white_mode_x,
        white_mode_y,
        marker="o",
        facecolors="white",
        edgecolors="#6a3d9a",
        label="White mode class",
        zorder=5
    )
    mode_axis.scatter(
        black_mode_x,
        black_mode_y,
        marker="s",
        facecolors="#6a3d9a",
        edgecolors="#6a3d9a",
        label="Black mode class",
        zorder=5
    )
    mode_axis.set_ylabel("Mode evaluation class")
    mode_axis.set_yticks([-1, 0, 1])
    mode_axis.set_yticklabels(["-", ".", "+"])
    mode_axis.set_ylim(-1.5, 1.5)

    score_handles, score_labels = (
        score_axis.get_legend_handles_labels()
    )
    mode_handles, mode_labels = (
        mode_axis.get_legend_handles_labels()
    )
    score_axis.legend(
        score_handles + [
            Patch(
                facecolor="#c5c5c5",
                label="Lighter bars (T): Trivial moves"
            )
        ] + mode_handles,
        score_labels + [
            "Lighter bars (T): Trivial moves"
        ] + mode_labels,
        loc="upper right"
    )

    figure.tight_layout()
    figure.savefig(plot_file, dpi=150)
    plt.close(figure)


def analyse_game(
        pgn_file,
        selected_multipv,
        progress_callback=None,
        output_folder=None):

    output = []
    pvm_only_output = []

    with open(pgn_file, "r", encoding="utf-8") as f:
        game = chess.pgn.read_game(f)

    if game is None:
        raise Exception("No valid PGN game found.")

    total_moves = sum(
        1 for _ in game.mainline_moves()
    )

    board = game.board()

    engine = chess.engine.SimpleEngine.popen_uci(
        STOCKFISH_PATH
    )

    try:

        move_number = 1

        for pgn_node in game.mainline():

            move = pgn_node.move
            moving_player = "White" if board.turn else "Black"

            legal_move_count = board.legal_moves.count()

            position_multipv = min(
                selected_multipv,
                legal_move_count
            )

            best_moves = analyse_position(
                engine,
                board,
                depth=DEPTH,
                multipv=position_multipv
            )

            bad_move_count = count_big_eval_drops(
                engine,
                board,
                depth=DEPTH,
                multipv=position_multipv,
                threshold=50
            )

            output.append("=" * 100)
            output.append(
                f"POSITION BEFORE MOVE {move_number} "
                f"({moving_player} to move)"
            )

            position_fen = board.fen()

            output.append(
                f"FEN: {position_fen}"
            )

            output.append(
                f"Legal Moves: {legal_move_count}"
            )

            output.append(
                f"Engine Lines Shown: {position_multipv}"
            )

            mode_class = mode_eval_class(
                best_moves
            )

            best_score = max(
                (candidate["score_cp"] for candidate in best_moves),
                default=None
            )
            one_good_move = (
                best_score is not None
                and sum(
                    1
                    for candidate in best_moves
                    if best_score - candidate["score_cp"] < 50
                ) == 1
            )
            tactical_move = False
            if one_good_move:
                best_move = chess.Move.from_uci(
                    best_moves[0]["uci"]
                )
                tactical_move = (
                    board.is_check()
                    or board.is_capture(best_move)
                )

            pvm_value = (
                f"{bad_move_count}{mode_class}"
            )
            if tactical_move:
                pvm_value += "(T)"

            output.append(
                f"PVM: {pvm_value}"
            )

            pvm_only_output.append(
                (
                    board.fullmove_number,
                    moving_player,
                    pvm_value
                )
            )

            output.append("")

            candidate_lines = []

            for rank, candidate in enumerate(
                best_moves,
                start=1
            ):

                candidate_line = (
                    f"{rank:>2}. "
                    f"{candidate['move']:<10} "
                    f"{candidate['uci']:<8} "
                    f"Eval: {candidate['eval']}"
                )

                candidate_lines.append(candidate_line)
                output.append(candidate_line)

            played_move = board.san(move)

            analysis_comment = [
                f"POSITION BEFORE MOVE {move_number} "
                f"({moving_player} to move)",
                f"FEN: {position_fen}",
                f"Legal Moves: {legal_move_count}",
                f"Engine Lines Shown: {position_multipv}",
                f"PVM: {pvm_value}",
                "",
                *candidate_lines,
                "",
                f"Actual Game Move ({moving_player}): {played_move}"
            ]

            if pgn_node.comment:
                pgn_node.comment += (
                    "\n\n" + "\n".join(analysis_comment)
                )
            else:
                pgn_node.comment = "\n".join(
                    analysis_comment
                )

            output.append("")
            output.append(
                f"Actual Game Move ({moving_player}): {played_move}"
            )
            output.append("")
            output.append("")

            board.push(move)

            move_number += 1

            if progress_callback:

                percent = (
                    (move_number - 1)
                    / total_moves
                ) * 100

                progress_callback(
                    percent,
                    move_number - 1,
                    total_moves
                )

    finally:
        engine.quit()

    base_name = os.path.splitext(
        os.path.basename(pgn_file)
    )[0]

    output_folder = output_folder or OUTPUT_FOLDER
    os.makedirs(output_folder, exist_ok=True)

    pvm_file = os.path.join(
        output_folder,
        f"{base_name}_PVM.txt"
    )

    with open(
            pvm_file,
            "w",
            encoding="utf-8") as f:

        pvm_values_by_move = {}

        for move_number, color, value in pvm_only_output:
            pvm_values_by_move.setdefault(
                move_number,
                {}
            )[color] = value

        for move_number, color_values in sorted(
                pvm_values_by_move.items()):
            move_values = [
                color_values[color]
                for color in ("White", "Black")
                if color in color_values
            ]

            f.write(
                f"{move_number}:  "
                f"{'  '.join(move_values)}\n"
            )

    plot_file = os.path.join(
        output_folder,
        f"{base_name}_PVM_plot.png"
    )
    save_pvm_plot(
        pvm_only_output,
        plot_file
    )

    pgn_output_file = os.path.join(
        output_folder,
        f"{base_name}_analysis.pgn"
    )
    with open(
            pgn_output_file,
            "w",
            encoding="utf-8") as f:
        game.accept(
            chess.pgn.FileExporter(f)
        )

    return "\n".join(output)


# ============================================================
# GUI
# ============================================================

class ChessAnalyzerUI:

    def __init__(self, root):

        self.root = root

        self.root.title(
            "PVM generator"
        )

        self.root.geometry(
            "1200x800"
        )

        self.selected_file = None

        tk.Label(
            root,
            text="PVM generator",
            font=("Segoe UI", 16, "bold")
        ).pack(pady=10)

        self.file_label = tk.Label(
            root,
            text="No PGN selected",
            fg="gray"
        )

        self.file_label.pack(pady=5)

        tk.Button(
            root,
            text="Choose PGN File",
            width=25,
            command=self.choose_file
        ).pack(pady=5)

        # ====================================================
        # MULTIPV SLIDER
        # ====================================================

        slider_frame = tk.Frame(root)
        slider_frame.pack(pady=10)

        tk.Label(
            slider_frame,
            text="Number of Engine Moves:"
        ).pack()

        self.multipv_var = tk.IntVar(value=6)

        tk.Scale(
            slider_frame,
            from_=2,
            to=20,
            orient=tk.HORIZONTAL,
            variable=self.multipv_var,
            length=400
        ).pack()

# ====================================================
# PROGRESS BAR
# ====================================================

        self.progress = ttk.Progressbar(
            root,
            orient="horizontal",
            length=500,
            mode="determinate"
        )

        self.progress.pack(pady=5)

        self.progress_label = tk.Label(
            root,
            text="Ready"
        )

        self.progress_label.pack()

        tk.Button(
            root,
            text="Analyse Game",
            width=25,
            bg="#4CAF50",
            fg="white",
            command=self.analyse_file
        ).pack(pady=10)

        download_frame = tk.Frame(root)
        download_frame.pack(pady=5)

        self.output_files = {}
        self.download_buttons = {}
        download_options = [
            ("pvm", "Download PVM Text"),
            ("graph", "Download Graph"),
            ("pgn", "Download Annotated PGN")
        ]

        for output_key, label in download_options:
            button = ttk.Button(
                download_frame,
                text=label,
                state=tk.DISABLED,
                command=lambda key=output_key: self.download_output(key)
            )
            button.pack(side=tk.LEFT, padx=5)
            self.download_buttons[output_key] = button

        self.output_tabs = ttk.Notebook(root)
        self.output_tabs.pack(
            fill="both",
            expand=True,
            padx=10,
            pady=10
        )

        self.report_tab = ttk.Frame(self.output_tabs)
        self.plot_tab = ttk.Frame(self.output_tabs)
        self.output_tabs.add(
            self.report_tab,
            text="Full Analysis"
        )
        self.output_tabs.add(
            self.plot_tab,
            text="PVM Graph"
        )

        self.results = scrolledtext.ScrolledText(
            self.report_tab,
            wrap=tk.WORD,
            font=("Consolas", 10)
        )

        self.results.pack(
            fill="both",
            expand=True,
            padx=5,
            pady=5
        )

        self.plot_canvas = tk.Canvas(
            self.plot_tab,
            background="white"
        )
        self.plot_canvas.pack(
            fill="both",
            expand=True
        )
        self.plot_image = None

    def choose_file(self):

        file_path = filedialog.askopenfilename(
            title="Choose PGN File",
            filetypes=[
                ("PGN Files", "*.pgn"),
                ("All Files", "*.*")
            ]
        )

        if file_path:

            self.selected_file = file_path

            self.file_label.config(
                text=file_path,
                fg="black"
            )

    def update_progress(
            self,
            percent,
            current,
            total):

        self.progress["value"] = percent

        self.progress_label.config(
            text=(
                f"Analysing move "
                f"{current}/{total}"
            )
        )

        self.root.update_idletasks()

    def display_pvm_plot(self, plot_file):

        image = tk.PhotoImage(file=plot_file)
        self.root.update_idletasks()

        available_width = max(
            self.root.winfo_width() - 60,
            1
        )
        scale = max(
            1,
            (image.width() + available_width - 1)
            // available_width
        )

        if scale > 1:
            image = image.subsample(scale, scale)

        self.plot_canvas.delete("all")
        self.plot_canvas.create_image(
            10,
            10,
            anchor=tk.NW,
            image=image
        )
        self.plot_canvas.configure(
            scrollregion=self.plot_canvas.bbox("all")
        )
        self.plot_image = image
        self.output_tabs.select(self.plot_tab)

    def download_output(self, output_key):

        source_path = self.output_files.get(output_key)

        if not source_path or not os.path.isfile(source_path):
            messagebox.showerror(
                "Output unavailable",
                "Run an analysis before downloading this output.",
                parent=self.root
            )
            return

        output_details = {
            "pvm": (
                "PVM text",
                ".txt",
                [("Text files", "*.txt")]
            ),
            "graph": (
                "PVM graph",
                ".png",
                [("PNG images", "*.png")]
            ),
            "pgn": (
                "Annotated PGN",
                ".pgn",
                [("PGN files", "*.pgn")]
            )
        }
        details = output_details.get(output_key)

        if details is None:
            raise ValueError(f"Unknown output type: {output_key}")

        label, extension, filetypes = details
        destination = filedialog.asksaveasfilename(
            parent=self.root,
            title=f"Save {label}",
            initialfile=os.path.basename(source_path),
            defaultextension=extension,
            filetypes=filetypes
        )

        if not destination:
            return

        if os.path.abspath(destination) == os.path.abspath(source_path):
            messagebox.showinfo(
                "Already saved",
                f"This output is already at:\n{source_path}",
                parent=self.root
            )
            return

        try:
            shutil.copy2(source_path, destination)
        except OSError as error:
            messagebox.showerror(
                "Download failed",
                str(error),
                parent=self.root
            )
            return

        messagebox.showinfo(
            "Download complete",
            f"{label} saved to:\n{destination}",
            parent=self.root
        )

    def analyse_file(self):

        if not self.selected_file:

            messagebox.showwarning(
                "No File",
                "Please choose a PGN file first."
            )

            return

        try:

            self.output_files = {}
            for button in self.download_buttons.values():
                button.configure(state=tk.DISABLED)

            self.results.delete(
                "1.0",
                tk.END
            )

            self.results.insert(
                tk.END,
                "Analysis running...\n\n"
            )
            self.output_tabs.select(self.report_tab)

            self.root.update()

            requested_multipv = self.multipv_var.get()

            report = analyse_game(
                self.selected_file,
                requested_multipv,
                progress_callback=self.update_progress
            )

            self.results.delete(
                "1.0",
                tk.END
            )

            self.results.insert(
                tk.END,
                report
            )

            base_name = os.path.splitext(
                os.path.basename(self.selected_file)
            )[0]
            plot_file = os.path.join(
                OUTPUT_FOLDER,
                f"{base_name}_PVM_plot.png"
            )
            pgn_output_file = os.path.join(
                OUTPUT_FOLDER,
                f"{base_name}_analysis.pgn"
            )
            pvm_file = os.path.join(
                OUTPUT_FOLDER,
                f"{base_name}_PVM.txt"
            )
            self.output_files = {
                "pvm": pvm_file,
                "graph": plot_file,
                "pgn": pgn_output_file
            }
            for button in self.download_buttons.values():
                button.configure(state=tk.NORMAL)

            self.display_pvm_plot(plot_file)

            messagebox.showinfo(
                "Finished",
                "Analysis completed successfully.\n\n"
                f"Annotated PGN:\n{pgn_output_file}\n\n"
                f"PVM graph:\n{plot_file}"
            )

        except Exception as e:

            messagebox.showerror(
                "Error",
                str(e)
            )


# ============================================================
# WEB SERVER
# ============================================================

logger = logging.getLogger(__name__)
app = FastAPI(title="PVM Generator")
JOBS = {}
JOBS_LOCK = threading.Lock()
ANALYSIS_SEMAPHORE = asyncio.Semaphore(1)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/")
async def index():
    index_file = Path(__file__).parent / "templates" / "index.html"
    return FileResponse(index_file, media_type="text/html")


async def run_analysis_job(job_id):

    try:
        async with ANALYSIS_SEMAPHORE:

            with JOBS_LOCK:
                job = JOBS[job_id]
                job["status"] = "running"

            def progress_callback(percent, current, total):
                with JOBS_LOCK:
                    job = JOBS.get(job_id)
                    if job is not None:
                        job.update({
                            "percent": percent,
                            "current": current,
                            "total": total
                        })

            with JOBS_LOCK:
                job = dict(JOBS[job_id])

            report = await asyncio.to_thread(
                analyse_game,
                job["input_path"],
                job["multipv"],
                progress_callback,
                job["output_folder"]
            )

            files = {
                "pvm": os.path.join(
                    job["output_folder"],
                    f"{job['base_name']}_PVM.txt"
                ),
                "graph": os.path.join(
                    job["output_folder"],
                    f"{job['base_name']}_PVM_plot.png"
                ),
                "pgn": os.path.join(
                    job["output_folder"],
                    f"{job['base_name']}_analysis.pgn"
                )
            }

            missing_files = [
                path
                for path in files.values()
                if not os.path.isfile(path)
            ]
            if missing_files:
                raise RuntimeError(
                    "Analysis finished without creating all output files."
                )

            with JOBS_LOCK:
                JOBS[job_id].update({
                    "status": "complete",
                    "percent": 100,
                    "report": report,
                    "files": files
                })

    except Exception as error:
        logger.exception("PVM analysis job %s failed", job_id)
        with JOBS_LOCK:
            if job_id in JOBS:
                JOBS[job_id].update({
                    "status": "error",
                    "error": str(error)
                })


@app.post("/api/jobs", status_code=202)
async def create_job(
        file: UploadFile = File(...),
        multipv: int = Form(...)):

    if not 2 <= multipv <= 20:
        raise HTTPException(
            status_code=422,
            detail="Engine lines must be between 2 and 20."
        )

    original_name = os.path.basename(
        (file.filename or "").replace("\\", "/")
    )
    if not original_name.lower().endswith(".pgn"):
        raise HTTPException(
            status_code=415,
            detail="Upload a .pgn file."
        )

    content = await file.read(MAX_UPLOAD_BYTES + 1)
    await file.close()

    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="PGN files must be 10 MB or smaller."
        )
    if not content:
        raise HTTPException(
            status_code=400,
            detail="The uploaded PGN file is empty."
        )

    base_name = re.sub(
        r"[^A-Za-z0-9_-]+",
        "_",
        Path(original_name).stem
    ).strip("_")[:80]
    if not base_name:
        base_name = "game"

    job_id = uuid.uuid4().hex
    job_folder = Path(OUTPUT_FOLDER) / job_id
    output_folder = job_folder / "output"
    job_folder.mkdir(parents=True)
    input_path = job_folder / f"{base_name}.pgn"
    input_path.write_bytes(content)

    with JOBS_LOCK:
        JOBS[job_id] = {
            "status": "queued",
            "percent": 0,
            "current": 0,
            "total": 0,
            "multipv": multipv,
            "base_name": base_name,
            "input_path": str(input_path),
            "output_folder": str(output_folder)
        }

    asyncio.create_task(run_analysis_job(job_id))
    return {
        "job_id": job_id,
        "status": "queued"
    }


@app.get("/api/jobs/{job_id}")
async def get_job_status(job_id: str):

    with JOBS_LOCK:
        job = JOBS.get(job_id)

    if job is None:
        raise HTTPException(status_code=404, detail="Analysis job not found.")

    response = {
        "status": job["status"],
        "percent": job["percent"],
        "current": job["current"],
        "total": job["total"]
    }
    if job.get("error"):
        response["error"] = job["error"]
    return response


@app.get("/api/jobs/{job_id}/result")
async def get_job_result(job_id: str):

    with JOBS_LOCK:
        job = JOBS.get(job_id)

    if job is None:
        raise HTTPException(status_code=404, detail="Analysis job not found.")
    if job["status"] != "complete":
        raise HTTPException(
            status_code=409,
            detail="Analysis is not complete."
        )

    return {
        "report": job["report"],
        "files": {
            name: f"/api/jobs/{job_id}/files/{name}"
            for name in ("pvm", "graph", "pgn")
        }
    }


@app.get("/api/jobs/{job_id}/files/{file_type}")
async def download_job_file(job_id: str, file_type: str):

    with JOBS_LOCK:
        job = JOBS.get(job_id)

    if job is None:
        raise HTTPException(status_code=404, detail="Analysis job not found.")
    if job["status"] != "complete":
        raise HTTPException(
            status_code=409,
            detail="Analysis outputs are not ready."
        )
    if file_type not in ("pvm", "graph", "pgn"):
        raise HTTPException(status_code=404, detail="Output not found.")

    file_path = job["files"][file_type]
    if not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="Output file not found.")

    media_types = {
        "pvm": "text/plain",
        "graph": "image/png",
        "pgn": "application/x-chess-pgn"
    }
    return FileResponse(
        file_path,
        media_type=media_types[file_type],
        filename=os.path.basename(file_path)
    )


# ============================================================
# APP START
# ============================================================

if __name__ == "__main__":

    root = tk.Tk()

    app = ChessAnalyzerUI(root)

    root.mainloop()