import argparse
import sys
from pathlib import Path

from harness.llm import MockLLM, OpenAICompatibleLLM
from harness.loop import HarnessLoop
from harness.state import State

BASE_DIR = Path(__file__).resolve().parent
TRACE_PATH = BASE_DIR / "traces" / "run.jsonl"
CHECKPOINT_PATH = BASE_DIR / "checkpoints" / "latest.json"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--task",
        default="读取 README.md，找到第一个标题，写入 output.txt",
    )
    parser.add_argument("--resume", action="store_true", help="从最近 checkpoint 恢复")
    parser.add_argument("--live", action="store_true", help="使用真实 OpenAI 兼容模型")
    parser.add_argument("--reset", action="store_true", help="清理 trace/checkpoint/output 后重跑")
    parser.add_argument("--max-turns", type=int, default=6)
    parser.add_argument(
        "--stop-after-tools",
        type=int,
        default=None,
        help="模拟中断：执行 N 次工具后暂停",
    )
    args = parser.parse_args()

    if args.reset:
        for p in [
            TRACE_PATH,
            CHECKPOINT_PATH,
            BASE_DIR / "workspace" / "output.txt",
        ]:
            if p.exists():
                p.unlink()

    llm = OpenAICompatibleLLM() if args.live else MockLLM()

    if args.resume:
        if not CHECKPOINT_PATH.exists():
            print("没有可恢复的 checkpoint，请先正常跑一次。")
            sys.exit(1)
        loop = HarnessLoop.resume(
            llm,
            trace_path=TRACE_PATH,
            checkpoint_path=CHECKPOINT_PATH,
            max_turns=args.max_turns,
            stop_after_tools=args.stop_after_tools,
        )
    else:
        loop = HarnessLoop(
            llm,
            task=args.task,
            trace_path=TRACE_PATH,
            checkpoint_path=CHECKPOINT_PATH,
            max_turns=args.max_turns,
            stop_after_tools=args.stop_after_tools,
        )

    state = loop.run()
    final_value = state.value if isinstance(state, State) else str(state)
    print(f"final_state={final_value}")
    print(f"trace={TRACE_PATH}")
    print(f"checkpoint={CHECKPOINT_PATH}")


if __name__ == "__main__":
    main()