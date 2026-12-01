import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext

import chess
import chess.pgn
import chess.engine


# ============================================================
# CONFIGURATION
# ============================================================

STOCKFISH_PATH = r"C:\Users\addiss01\OneDrive - BBC\Desktop\PVM code\stockfish\stockfish-windows-x86-64-universal.exe"

DEPTH = 12
MULTIPV = 6


# ============================================================
# STOCKFISH HELPERS
# ============================================================

def format_score(score, turn):
    """
    Converts Stockfish evaluation into a readable string.
    Positive values are good for the side to move.
    """

    pov_score = score.pov(turn)

    if pov_score.is_mate():
        return f"Mate in {pov_score.mate()}"

    cp = pov_score.score()

    if cp is None:
        return "N/A"

    return f"{cp / 100:.2f}"


def analyse_position(engine, board, depth=12, multipv=6):
    """
    Return MultiPV analysis.
    """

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
            "eval": format_score(
                item["score"],
                board.turn
            )
        })

    return results


def analyse_game(pgn_file):
    """
    Analyse entire game and return text report.
    """

    output = []

    with open(pgn_file, "r", encoding="utf-8") as f:
        game = chess.pgn.read_game(f)

    if game is None:
        raise Exception("No valid PGN game found.")

    board = game.board()

    engine = chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH)

    try:

        move_number = 1

        for move in game.mainline_moves():

            output.append("=" * 80)
            output.append(
                f"POSITION BEFORE MOVE {move_number}"
            )
            output.append(
                f"FEN: {board.fen()}"
            )
            output.append("")

            best_moves = analyse_position(
                engine,
                board,
                depth=DEPTH,
                multipv=MULTIPV
            )

            for rank, candidate in enumerate(best_moves, start=1):

                output.append(
                    f"{rank}. "
                    f"{candidate['move']:10s} "
                    f"({candidate['uci']})   "
                    f"Eval: {candidate['eval']}"
                )

            played_move = board.san(move)

            output.append("")
            output.append(
                f"Actual Game Move: {played_move}"
            )
            output.append("")
            output.append("")

            board.push(move)

            move_number += 1

    finally:
        engine.quit()

    return "\n".join(output)


# ============================================================
# GUI
# ============================================================

class ChessAnalyzerUI:

    def __init__(self, root):

        self.root = root

        self.root.title(
            "Chess PGN Analyzer"
        )

        self.root.geometry(
            "1000x750"
        )

        self.selected_file = None

        title = tk.Label(
            root,
            text="Chess PGN Analyzer",
            font=("Segoe UI", 16, "bold")
        )
        title.pack(pady=10)

        self.file_label = tk.Label(
            root,
            text="No PGN selected",
            fg="gray"
        )
        self.file_label.pack(pady=5)

        choose_button = tk.Button(
            root,
            text="Choose PGN File",
            width=25,
            command=self.choose_file
        )
        choose_button.pack(pady=5)

        analyse_button = tk.Button(
            root,
            text="Analyse Game",
            width=25,
            bg="#4CAF50",
            fg="white",
            command=self.analyse_file
        )
        analyse_button.pack(pady=10)

        self.results = scrolledtext.ScrolledText(
            root,
            wrap=tk.WORD,
            font=("Consolas", 10)
        )

        self.results.pack(
            fill="both",
            expand=True,
            padx=10,
            pady=10
        )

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

    def analyse_file(self):

        if not self.selected_file:

            messagebox.showwarning(
                "No File",
                "Please choose a PGN file first."
            )

            return

        try:

            self.results.delete(
                "1.0",
                tk.END
            )

            self.results.insert(
                tk.END,
                "Analysis running...\n\n"
            )

            self.root.update()

            report = analyse_game(
                self.selected_file
            )

            self.results.delete(
                "1.0",
                tk.END
            )

            self.results.insert(
                tk.END,
                report
            )

            messagebox.showinfo(
                "Finished",
                "Analysis completed successfully."
            )

        except Exception as e:

            messagebox.showerror(
                "Error",
                str(e)
            )


# ============================================================
# START APPLICATION
# ============================================================

if __name__ == "__main__":

    root = tk.Tk()

    app = ChessAnalyzerUI(root)

    root.mainloop()