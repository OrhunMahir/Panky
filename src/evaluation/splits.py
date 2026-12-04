"""Creates eval/holdout_ids.txt once: training invoices set aside to confirm changes, never to tune.

uv run python -m evaluation.splits [--size 100] [--seed 42]
    uv run python -m evaluation.splits --list dev|holdout|all   (the ids, one per line)
"""

import argparse
import random
from collections import defaultdict

from .common import HOLDOUT_FILE, SPLITS, ground_truths, split_ids


def make_holdout(size: int, seed: int) -> list[str]:
    """`size` ids, the same share of each disposition as in train, the same for the same seed."""
    truths = ground_truths()
    if size >= len(truths) / 2:
        raise SystemExit(
            f"A holdout of {size} from {len(truths)} invoices leaves too little dev to tune on; "
            "use --size below half of train."
        )
    by_disposition: dict[str, list[str]] = defaultdict(list)
    for truth in truths:
        by_disposition[truth.disposition.value].append(truth.id)

    rng = random.Random(seed)
    chosen: list[str] = []
    for disposition in sorted(by_disposition):
        ids = sorted(by_disposition[disposition])
        share = round(size * len(ids) / len(truths))
        chosen += rng.sample(ids, min(share, len(ids)))
    return sorted(chosen)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--size", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--force", action="store_true", help="replace an existing holdout")
    parser.add_argument("--list", choices=SPLITS, help="print the ids of a split and stop")
    arguments = parser.parse_args()

    if arguments.list:
        print("\n".join(sorted(split_ids(arguments.list))))
        return

    if HOLDOUT_FILE.exists() and not arguments.force:
        raise SystemExit(
            f"{HOLDOUT_FILE} exists; the holdout is fixed once. Use --force only "
            "if the team agrees, and say so in the run log."
        )
    ids = make_holdout(arguments.size, arguments.seed)
    HOLDOUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    HOLDOUT_FILE.write_text("\n".join(ids) + "\n")
    print(f"Wrote {len(ids)} holdout ids to {HOLDOUT_FILE}. Commit it now.")


if __name__ == "__main__":
    main()
