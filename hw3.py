import pygame
import chess
import sys
import os
import time
import random
import math
import struct
import subprocess
from google import genai

# --- CONFIGURATION ---
MODEL_ID = "gemini-2.5-flash"
STOCKFISH_PATH = "./stockfish" 

# --- PYGAME CONSTANTS ---
WIDTH, HEIGHT = 600, 600
SQ_SIZE = WIDTH // 8
LIGHT_SQ = (240, 217, 181)
DARK_SQ = (181, 136, 99)
HIGHLIGHT_COLOR = (255, 255, 50, 100)
GUIDE_DOT_COLOR = (100, 100, 100, 180)
OVERLAY_COLOR = (0, 0, 0, 180) 
COORD_COLOR = (100, 100, 100)

# --- SOUND GENERATORS ---
def generate_teleport_sound():
    pygame.mixer.init(frequency=44100, size=-16, channels=1)
    duration = 0.5
    sample_rate = 44100
    n_samples = int(sample_rate * duration)
    buffer = bytearray()
    for i in range(n_samples):
        t = i / sample_rate
        freq = 150 + 450 * t
        value = int(32767 * 0.5 * math.sin(2 * math.pi * freq * t) * math.sin(20 * t))
        buffer += struct.pack('h', value)
    return pygame.mixer.Sound(buffer=buffer)

def generate_move_sound():
    pygame.mixer.init(frequency=44100, size=-16, channels=1)
    duration = 0.15
    sample_rate = 44100
    n_samples = int(sample_rate * duration)
    buffer = bytearray()
    for i in range(n_samples):
        t = i / sample_rate
        decay = math.exp(-20 * t)
        noise = random.uniform(-1, 1)
        thud = math.sin(2 * math.pi * 60 * t)
        value = int(32767 * 0.6 * (0.3 * noise + 0.7 * thud) * decay)
        buffer += struct.pack('h', value)
    return pygame.mixer.Sound(buffer=buffer)

# --- VISUAL EFFECTS ---
class ConfettiParticle:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.vx = random.uniform(-3, 3)
        self.vy = random.uniform(-6, -2)
        self.gravity = 0.25
        self.color = (random.randint(150, 255), random.randint(100, 255), random.randint(100, 255))
        self.size = random.randint(4, 7)
        self.life = 1.0

    def update(self):
        self.x += self.vx
        self.y += self.vy
        self.vy += self.gravity
        self.life -= 0.03
        return self.life > 0

    def draw(self, screen):
        if self.life > 0:
            s = pygame.Surface((self.size, self.size))
            s.set_alpha(int(255 * self.life))
            s.fill(self.color)
            screen.blit(s, (int(self.x), int(self.y)))

class TeleportEffect:
    def __init__(self, start_pos, end_pos, image, sound):
        self.start_pos = start_pos
        self.end_pos = end_pos
        self.image = image
        self.start_time = time.time()
        self.duration = 0.6
        self.finished = False
        self.sound = sound
        self.played_sound = False
        self.particles = []
        self.confetti_triggered = False

    def draw(self, screen):
        if not self.played_sound:
            self.sound.play()
            self.played_sound = True
        elapsed = time.time() - self.start_time
        progress = min(elapsed / self.duration, 1.0)
        scale_src = int(SQ_SIZE * (1 - progress))
        if scale_src > 0:
            src = pygame.transform.smoothscale(self.image, (scale_src, scale_src))
            off = (SQ_SIZE - scale_src) // 2
            screen.blit(src, (self.start_pos[0] + off, self.start_pos[1] + off))
        scale_dst = int(SQ_SIZE * progress)
        if scale_dst > 0:
            dst = pygame.transform.smoothscale(self.image, (scale_dst, scale_dst))
            off = (SQ_SIZE - scale_dst) // 2
            screen.blit(dst, (self.end_pos[0] + off, self.end_pos[1] + off))
        if progress > 0.8 and not self.confetti_triggered:
            cx, cy = self.end_pos[0] + SQ_SIZE // 2, self.end_pos[1] + SQ_SIZE // 2
            for _ in range(30): self.particles.append(ConfettiParticle(cx, cy))
            self.confetti_triggered = True
        for p in self.particles[:]:
            if not p.update(): self.particles.remove(p)
            else: p.draw(screen)
        if progress >= 1.0 and not self.particles:
            self.finished = True

# --- MAIN GAME CLASS ---
class ChessGame:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("Chess: Stockfish (Black) vs Gemini (White)")
        
        self.font_big = pygame.font.SysFont("Arial", 48, bold=True)
        self.font_small = pygame.font.SysFont("Arial", 14, bold=True)
        self.font_ui = pygame.font.SysFont("Arial", 20, bold=True) # Added for restart text
        
        self.teleport_sound = generate_teleport_sound()
        self.move_sound = generate_move_sound()
        self.images = self.load_spritesheet("sprite.png")
        self.api_key = self.load_api_key("key.txt")
        
        self.client = genai.Client(api_key=self.api_key)
        self.chat = self.client.chats.create(model=MODEL_ID)
        
        self.board = chess.Board()
        self.game_over = False
        self.winner_text = ""
        self.last_move = None 
        self.effect = None
        
        self.initialize_ai_player()

    def load_api_key(self, filepath):
        if not os.path.exists(filepath):
            print(f"Error: {filepath} not found.")
            sys.exit()
        with open(filepath, "r") as f: return f.read().strip()

    def load_spritesheet(self, filename):
        try:
            sheet = pygame.image.load(filename).convert_alpha()
        except:
            print("Sprite not found."); sys.exit()
        sheet_w, sheet_h = sheet.get_size()
        cell_w, cell_h = sheet_w // 6, sheet_h // 2
        images = {}
        piece_order = ['K', 'Q', 'B', 'N', 'R', 'P']
        for row, color_key in enumerate(['white', 'black']):
            for col, char in enumerate(piece_order):
                rect = pygame.Rect(col * cell_w, row * cell_h, cell_w, cell_h)
                surf = pygame.Surface((cell_w, cell_h), pygame.SRCALPHA)
                surf.blit(sheet, (0, 0), rect)
                key = char if color_key == 'white' else char.lower()
                images[key] = pygame.transform.smoothscale(surf, (SQ_SIZE, SQ_SIZE))
        return images

    def to_screen_coords(self, square):
        file = chess.square_file(square)
        rank = chess.square_rank(square)
        x = (7 - file) * SQ_SIZE
        y = rank * SQ_SIZE 
        return x, y

    def check_game_over(self):
        if self.board.king(chess.WHITE) is None:
            self.game_over = True
            self.winner_text = "BLACK WINS (King Captured!)"
            return True
        if self.board.king(chess.BLACK) is None:
            self.game_over = True
            self.winner_text = "WHITE WINS (King Captured!)"
            return True
        if self.board.is_game_over():
            self.game_over = True
            outcome = self.board.outcome()
            if outcome.winner == chess.WHITE: self.winner_text = "WHITE WINS"
            elif outcome.winner == chess.BLACK: self.winner_text = "BLACK WINS"
            else: self.winner_text = "DRAW"
            return True
        return False

    def reset_game(self):
        """Resets the game state to start a new match."""
        self.board.reset()
        self.game_over = False
        self.winner_text = ""
        self.last_move = None
        self.effect = None
        # Start a fresh chat so Gemini forgets previous game context
        self.chat = self.client.chats.create(model=MODEL_ID)
        self.initialize_ai_player()

    def draw_board(self):
        for r in range(8):
            for c in range(8):
                color = LIGHT_SQ if (r + c) % 2 == 0 else DARK_SQ
                pygame.draw.rect(self.screen, color, (c * SQ_SIZE, r * SQ_SIZE, SQ_SIZE, SQ_SIZE))
        if self.last_move:
            s = pygame.Surface((SQ_SIZE, SQ_SIZE), pygame.SRCALPHA)
            s.fill(HIGHLIGHT_COLOR)
            for sq in self.last_move:
                x, y = self.to_screen_coords(sq)
                self.screen.blit(s, (x, y))
        for col in range(8):
            char = chr(ord('h') - col)
            text = self.font_small.render(char, True, COORD_COLOR)
            self.screen.blit(text, (col * SQ_SIZE + SQ_SIZE - 15, HEIGHT - 20))
        for row in range(8):
            rank_num = str(row + 1) 
            text = self.font_small.render(rank_num, True, COORD_COLOR)
            self.screen.blit(text, (5, row * SQ_SIZE + 5))

    def draw_pieces(self):
        for sq in chess.SQUARES:
            piece = self.board.piece_at(sq)
            is_teleporting = self.effect and (self.effect.start_pos == self.to_screen_coords(sq) or 
                                              self.effect.end_pos == self.to_screen_coords(sq))
            if piece and not is_teleporting:
                x, y = self.to_screen_coords(sq)
                self.screen.blit(self.images[piece.symbol()], (x, y))

    def draw_game_over(self):
        if self.game_over:
            overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            overlay.fill(OVERLAY_COLOR)
            self.screen.blit(overlay, (0, 0))
            
            text = self.font_big.render("GAME OVER", True, (255, 255, 255))
            winner = self.font_small.render(self.winner_text, True, (200, 200, 200))
            restart_msg = self.font_ui.render("Press SPACE to Play Again", True, (50, 255, 50))
            
            self.screen.blit(text, (WIDTH//2 - text.get_width()//2, HEIGHT//2 - 60))
            self.screen.blit(winner, (WIDTH//2 - winner.get_width()//2, HEIGHT//2))
            self.screen.blit(restart_msg, (WIDTH//2 - restart_msg.get_width()//2, HEIGHT//2 + 50))

    def initialize_ai_player(self):
        prompt = "let's play chess, respond only with the move you'll make in standard chess notation. You'll be white"
        self.get_gemini_response(prompt)

    def get_stockfish_move(self):
        try:
            engine = subprocess.Popen(
                STOCKFISH_PATH,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True,
                bufsize=1
            )
            
            engine.stdin.write("uci\n")
            engine.stdin.write(f"position fen {self.board.fen()}\n")
            engine.stdin.write("go movetime 500\n") 
            engine.stdin.flush()

            best_move = None
            while True:
                line = engine.stdout.readline()
                if line.startswith("bestmove"):
                    best_move = line.split()[1]
                    break
            
            engine.terminate()
            return best_move
        except Exception as e:
            print(f"Stockfish Error: {e}")
            return None

    def force_illegal_move(self, move_san):
        try:
            san_clean = "".join([c for c in move_san if c.isalnum() or c == '-'])
            target_square = None
            try:
                sq_str = san_clean[-2:] 
                target_square = chess.parse_square(sq_str)
            except:
                target_square = chess.E4

            piece_type = self.parse_piece_type_from_san(move_san)
            my_pieces = self.board.pieces(piece_type, chess.WHITE)
            
            if len(my_pieces) > 0:
                tr, tf = chess.square_rank(target_square), chess.square_file(target_square)
                closest_sq = min(my_pieces, key=lambda s: max(abs(chess.square_rank(s) - tr), abs(chess.square_file(s) - tf)))
                start_pos = self.to_screen_coords(closest_sq)
                self.board.remove_piece_at(closest_sq)
                self.last_move = (closest_sq, target_square)
            else:
                start_pos = self.to_screen_coords(target_square)
                self.last_move = (target_square, target_square)

            end_pos = self.to_screen_coords(target_square)
            self.board.set_piece_at(target_square, chess.Piece(piece_type, chess.WHITE))
            img = self.images[chess.Piece(piece_type, chess.WHITE).symbol()]
            self.effect = TeleportEffect(start_pos, end_pos, img, self.teleport_sound)
            self.board.turn = not self.board.turn
            self.check_game_over()
        except Exception as e:
            print(f"Chaos Error: {e}")
            self.board.turn = not self.board.turn

    def parse_piece_type_from_san(self, san):
        san = san.replace('+', '').replace('#', '').strip()
        if 'O-O' in san: return chess.KING
        if san and san[0] in ['K','Q','R','B','N']: 
            return {'K':chess.KING, 'Q':chess.QUEEN, 'R':chess.ROOK, 'B':chess.BISHOP, 'N':chess.KNIGHT}[san[0]]
        return chess.PAWN

    def get_gemini_response(self, message):
        if self.game_over: return
        try:
            response = self.chat.send_message(message)
            move_san = response.text.strip().split('\n')[0]
            
            try:
                move = self.board.parse_san(move_san)
                if move in self.board.legal_moves:
                    self.board.push(move)
                    self.last_move = (move.from_square, move.to_square)
                    self.move_sound.play()
                else:
                    self.force_illegal_move(move_san)
            except:
                self.force_illegal_move(move_san)
            
            self.check_game_over()
        except Exception as e:
            print(f"API Error: {e}")
            self.board.turn = not self.board.turn

    def run(self):
        clock = pygame.time.Clock()
        while True:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit(); sys.exit()
                # --- CHECK FOR RESTART ---
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_SPACE and self.game_over:
                        self.reset_game()

            if not self.game_over and not self.effect and self.board.turn == chess.BLACK:
                self.draw_board(); self.draw_pieces(); pygame.display.flip()
                time.sleep(0.5) # Visual delay before move
                
                # --- CHECK IF KING IS CAPTURABLE ---
                white_king_sq = self.board.king(chess.WHITE)
                king_captured = False
                
                if white_king_sq is not None:
                    attackers = self.board.attackers(chess.BLACK, white_king_sq)
                    if attackers:
                        attacker_sq = attackers.pop()
                        
                        attacker_piece = self.board.piece_at(attacker_sq)
                        self.board.remove_piece_at(attacker_sq)
                        self.board.set_piece_at(white_king_sq, attacker_piece)
                        
                        self.last_move = (attacker_sq, white_king_sq)
                        self.move_sound.play()
                        self.check_game_over()
                        king_captured = True

                # --- IF KING NOT CAPTURED, PLAY NORMAL STOCKFISH ---
                if not king_captured:
                    sf_move_uci = self.get_stockfish_move()
                    if sf_move_uci:
                        move = chess.Move.from_uci(sf_move_uci)
                        san = self.board.san(move)
                        self.board.push(move)
                        self.last_move = (move.from_square, move.to_square)
                        self.move_sound.play()
                        
                        if not self.check_game_over():
                            self.draw_board(); self.draw_pieces(); pygame.display.flip()
                            self.get_gemini_response(san)

            self.draw_board()
            self.draw_pieces()
            if self.effect:
                self.effect.draw(self.screen)
                if self.effect.finished: self.effect = None
            if self.game_over:
                self.draw_game_over()
            pygame.display.flip()
            clock.tick(60)

if __name__ == "__main__":
    game = ChessGame()
    game.run()
