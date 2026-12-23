import threading
import time
import random
from pynput import keyboard, mouse

running = False

def toggle():
    global running
    running = not running
    print(f"自动滚动 {'已开启' if running else '已关闭'}")

def on_activate():
    toggle()

# 全局热键 Ctrl+O
hotkey = keyboard.GlobalHotKeys({'<ctrl>+i': on_activate})
mouse_controller = mouse.Controller()

def auto_scroll():
    """模拟自然滚动：连续滚9下，然后停顿约1秒，偶尔加入其他行为"""
    while True:
        if running:
            # --- 连续滚动 9 下 ---
            for _ in range(9):
                # 每一下的滚动量有微小随机波动
                scroll_amount = random.randint(-2, -1)  # 每下滚1~2行
                mouse_controller.scroll(0, scroll_amount)
                time.sleep(random.uniform(0.05, 0.5))   # 两下之间短间隔

            # --- 停顿约 1 秒 ---
            time.sleep(random.uniform(0.03, 0.5))

            # --- 偶尔加入自然行为 ---
            # 15% 概率额外长停顿
            if random.random() < 0.05:
                time.sleep(random.uniform(2.0, 5.0))
            # 5% 概率轻微回滚
            elif random.random() < 0.005:
                mouse_controller.scroll(0, 1)           # 向上滚1行
                time.sleep(random.uniform(0.3, 0.6))
        else:
            time.sleep(0.1)

if __name__ == '__main__':
    hotkey.start()
    scroll_thread = threading.Thread(target=auto_scroll, daemon=True)
    scroll_thread.start()

    print("脚本已启动，按下 Ctrl+I 开/关自动滚轮，按 Ctrl+C 退出。")
    try:
        hotkey.join()
    except KeyboardInterrupt:
        print("\n脚本已退出。")