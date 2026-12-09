"""Compare archived AVeriTeC decisions and current aggregation on identical evidence."""

import json
import sys
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT)]

from app.services.rag_retrieval import evaluate_claims_and_synthesize  # noqa: E402

from shared.contracts.verification import EvidencePassage  # noqa: E402

DECISIVE = {"supported", "refuted"}


def score(pairs: list[tuple[str, str]]) -> dict[str, object]:
    counts = Counter(pairs)
    correct = sum(gold == decision for gold, decision in pairs)
    decisive = sum(decision in DECISIVE for _, decision in pairs)
    correct_decisive = sum(gold == decision and decision in DECISIVE for gold, decision in pairs)
    insufficient = sum(gold == "abstain" for gold, _ in pairs)
    false_decisive = sum(gold == "abstain" and decision in DECISIVE for gold, decision in pairs)
    return {
        "cases": len(pairs),
        "three_way_agreement": correct / len(pairs),
        "decisive": decisive,
        "correct_decisive": correct_decisive,
        "decisive_accuracy": correct_decisive / decisive if decisive else None,
        "false_decisive_on_insufficient": false_decisive,
        "false_decisive_rate": false_decisive / insufficient if insufficient else None,
        "confusion": {
            f"{gold}:{decision}": count for (gold, decision), count in sorted(counts.items())
        },
    }


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("recorded_results", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    previous: list[tuple[str, str]] = []
    current: list[tuple[str, str]] = []
    skipped = 0
    for line in args.recorded_results.read_text(encoding="utf-8").splitlines():
        case = json.loads(line)
        proof = case["fact_proof"]
        if "error" in proof:
            skipped += 1
            continue
        passages = [EvidencePassage.model_validate(item) for item in proof["passages"]]
        claims = [(item["claim_text"], item["check_worthiness"]) for item in proof["claims"]]
        _, verdict, score_value, _ = evaluate_claims_and_synthesize(claims, passages)
        assert score_value is None
        gold = case["gold"] if case["gold"] in DECISIVE else "abstain"
        previous.append((gold, proof["mapped_verdict"]))
        current.append((gold, verdict if verdict in DECISIVE else "abstain"))
    result = json.dumps(
        {"archived": score(previous), "current_policy": score(current), "skipped": skipped},
        indent=2,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(result + "\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
