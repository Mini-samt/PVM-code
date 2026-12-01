import chess
import chess.pgn
import chess.engine
from pathlib import Path


STOCKFISH_PATH = r"C:\Users\addiss01\AppData\Local\Python\pythoncore-3.14-64\python.exe"

PGN_FILE = "game.pgn"

DEPTH = 18
MULTIPV = 6


def format_score(score, turn):
    """
    Convert Stockfish evaluation to readable form.
    Positive = good for White.
    """

    pov_score = score.pov(turn)

    if pov_score.is_mate():
        return f"M{pov_score.mate()}"

    cp = pov_score.score()
    return f"{cp / 100:.2f}"


def analyse_position(engine, board, depth=18, multipv=6):
    info = engine.analyse(
        board,
        chess.engine.Limit(depth=depth),
        multipv=multipv,
    )

    results = []

    for entry in info:
        move = entry["pv"][0]
        score = entry["score"]

        results.append(
            {
                "move": board.san(move),
                "uci": move.uci(),
                "eval": format_score(score, board.turn),
            }
        )

    return results


def main():

    with open(PGN_FILE, "r", encoding="utf-8") as f:
        game = chess.pgn.read_game(f)

    if game is None:
        raise ValueError("No game found in PGN.")

    board = game.board()

    engine = chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH)

    move_number = 1

    try:
        for move in game.mainline_moves():

            print("=" * 80)
            print(f"POSITION BEFORE MOVE {move_number}")
            print(f"FEN: {board.fen()}")
            print()

            best_moves = analyse_position(
                engine,
                board,
                depth=DEPTH,
                multipv=MULTIPV,
            )

            for rank, candidate in enumerate(best_moves, start=1):
                print(
                    f"{rank}. "
                    f"{candidate['move']:8s} "
                    f"({candidate['uci']}) "
                    f"Eval: {candidate['eval']}"
                )

            played_move = board.san(move)

            print()
            print(f"Actual game move: {played_move}")
            print()

            board.push(move)
            move_number += 1

    finally:
        engine.quit()


if __name__ == "__main__":
    main()
