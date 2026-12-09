"""Compare the registered TinyBERT model and live Fact Proof on AVeriTeC claims."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]
REVISION = "7c62d1ec8df3fb560d6efe2b85fa191135636f81"
SOURCE = f"https://github.com/MichSchli/AVeriTeC/blob/{REVISION}/data/dev.json"
GOLD = {"Supported": "supported", "Refuted": "refuted", "Not Enough Evidence": "abstain"}
DECISIVE = {"supported", "refuted"}


def analyze_nlp(service, text):
    result = service.analyze(user_text=text)
    if result.status.value in ("unavailable_model", "error"):
        raise RuntimeError(f"TinyBERT failed to run: {result.status.value}")
    return {
        "status": result.status.value,
        "verdict": result.verdict,
        "mapped_verdict": {
            "potentially_fake": "refuted",
            "potentially_reliable": "supported",
        }.get(result.verdict, "abstain"),
        "confidence": result.confidence,
    }


def claim_key(text):
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def url_key(url):
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        return None
    archived = re.match(r"https?://web\.archive\.org/web/[^/]+/(https?://.+)", url)
    if archived:
        url = archived[1]
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    if not parsed.hostname:
        return None
    query = urlencode(
        sorted(
            (key, value)
            for key, value in parse_qsl(parsed.query, keep_blank_values=True)
            if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid"}
        )
    )
    return (
        parsed.hostname.removeprefix("www.")
        + parsed.path.rstrip("/")
        + (f"?{query}" if query else "")
    )


def prepare_cases(dataset, per_label, seed):
    from ai.nlp.preprocessing.text import count_alphabetic_tokens

    rows = json.loads(dataset.read_text(encoding="utf-8"))
    buckets = {verdict: [] for verdict in GOLD.values()}
    keys = {claim_key(row["claim"]) for row in rows if row["label"] in GOLD}
    overlaps = set()
    for split in ("train", "valid", "test"):
        with (ROOT / f"datasets/raw/combined_v2/{split}.tsv").open(
            encoding="utf-8", newline=""
        ) as handle:
            for row in csv.DictReader(handle, delimiter="\t"):
                key = claim_key(row["text"])
                if key in keys:
                    overlaps.add(key)
    seen = set(overlaps)
    for index, row in enumerate(rows):
        claim = " ".join(row["claim"].split())
        words = count_alphabetic_tokens(claim)
        label = GOLD.get(row["label"])
        key = claim_key(claim)
        if not label or not 10 <= words <= 35 or key in seen:
            continue
        review_url = row.get("fact_checking_article")
        if not url_key(review_url):
            continue
        seen.add(key)
        gold_urls = sorted(
            {
                answer["source_url"]
                for question in row["questions"]
                for answer in question["answers"]
                if url_key(answer.get("source_url"))
            }
        )
        buckets[label].append(
            {
                "case_id": f"dev-{index:03d}",
                "claim": claim,
                "words": words,
                "claim_date": row.get("claim_date"),
                "gold": label,
                "original_label": row["label"],
                "gold_fact_check_url": review_url,
                "gold_evidence_urls": gold_urls,
                "gold_justification": row.get("justification"),
            }
        )
    rng = random.Random(seed)
    sample = [item for pool in buckets.values() for item in rng.sample(pool, per_label)]
    rng.shuffle(sample)
    return sample, len(overlaps)


def score(rows, system):
    counts = Counter((row["gold"], row[system]["mapped_verdict"]) for row in rows)
    labels = ("supported", "refuted", "abstain")
    decided = sum(n for (_, verdict), n in counts.items() if verdict in DECISIVE)
    correct = counts["supported", "supported"] + counts["refuted", "refuted"]
    return {
        "total": len(rows),
        "three_way_agreement": sum(counts[label, label] for label in labels) / len(rows),
        "decisive": decided,
        "correct_decisive": correct,
        "accuracy_when_decisive": correct / decided if decided else None,
        "abstentions": len(rows) - decided,
        "decisive_on_insufficient_evidence": sum(counts["abstain", label] for label in DECISIVE),
        "confusion_matrix": {
            label: {prediction: counts[label, prediction] for prediction in labels}
            for label in labels
        },
    }


def summarize(rows, info, output):
    evaluated = [row for row in rows if "error" not in row["fact_proof"]]
    if not evaluated:
        raise RuntimeError("Fact Proof returned no scorable results.")
    nlp, proof = (score(evaluated, name) for name in ("tinybert", "fact_proof"))
    eligible = [row for row in evaluated if row["words"] >= 15]
    citations = Counter()
    for row in evaluated:
        passages = row["fact_proof"]["passages"]
        expected = set(map(url_key, [row["gold_fact_check_url"], *row["gold_evidence_urls"]]))
        emitted = {url_key(passage["url"]) for passage in passages}
        emitted.discard(None)
        citations["cases_with_citations"] += bool(emitted)
        citations["cases_with_exact_gold_url"] += bool(emitted & expected)
        if row["gold"] in DECISIVE and row["fact_proof"]["mapped_verdict"] != row["gold"]:
            citations[
                "misses_with_gold_url" if emitted & expected else "misses_without_gold_url"
            ] += 1
            citations["misses_with_no_citation"] += not emitted
    summary = {
        **info,
        "selected_cases": len(rows),
        "uncaught_fact_proof_errors": len(rows) - len(evaluated),
        "tinybert": nlp,
        "fact_proof": proof,
        "at_least_15_words": {
            name: score(eligible, name) if eligible else None for name in ("tinybert", "fact_proof")
        },
        "fact_proof_provider_statuses": {
            provider: dict(Counter(row["fact_proof"][provider]["status"] for row in evaluated))
            for provider in ("news", "wikipedia")
        },
        "citations": dict(citations),
    }
    if all("candidate" in row for row in evaluated):
        summary["candidate"] = score(evaluated, "candidate")
        if eligible:
            summary["at_least_15_words"]["candidate"] = score(eligible, "candidate")
    (output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    def percentage(value):
        return "n/a" if value is None else f"{value:.1%}"

    lines = [
        "# Fact Proof benchmark on AVeriTeC",
        "",
        f"Source: [AVeriTeC development split]({SOURCE}), research use under CC BY-NC 4.0.",
        f"Selected {len(rows)} cases with 10–35 alphabetic words; "
        f"scored {len(evaluated)} on both systems.",
        f"Sampling seed {info['seed']}; TinyBERT checkpoint `{info['model']}`.",
        "",
        "| Metric | TinyBERT alone | Fact Proof |",
        "| --- | ---: | ---: |",
        f"| Three-way agreement | {percentage(nlp['three_way_agreement'])} "
        f"| {percentage(proof['three_way_agreement'])} |",
        f"| Correct decisive verdicts | {nlp['correct_decisive']} | {proof['correct_decisive']} |",
        f"| Accuracy when decisive | {percentage(nlp['accuracy_when_decisive'])} "
        f"| {percentage(proof['accuracy_when_decisive'])} |",
        f"| Abstentions | {nlp['abstentions']} | {proof['abstentions']} |",
        f"| Decisive on insufficient evidence | {nlp['decisive_on_insufficient_evidence']} "
        f"| {proof['decisive_on_insufficient_evidence']} |",
        "",
        f"Fact Proof cited a URL for {citations['cases_with_citations']} cases. "
        f"{citations['cases_with_exact_gold_url']} included a URL "
        "from the reference evidence or fact-check.",
        "Exact URL overlap measures retrieval of known sources. It does not assess alternate "
        "sources or whether the quoted passage supports the verdict.",
        "",
        "A nondecisive output maps to abstain for scoring. The original system verdicts are "
        "preserved in the case results. Gold labels are historical and retrieval is live.",
        "This balanced sample is diagnostic; the scores are not estimates of overall "
        "production accuracy. No gold text or links were passed to either system.",
        "",
        "Fact Proof used public news search, publisher feeds, Wikipedia and the registered "
        "local NLI model. Optional API-key providers were disabled.",
    ]
    if "candidate" in summary:
        candidate = summary["candidate"]
        lines.extend(
            [
                "",
                f"Separate checkpoint `{info['candidate_model']}` had "
                f"{percentage(candidate['three_way_agreement'])} three-way agreement, "
                f"{candidate['correct_decisive']} correct decisive verdicts, "
                f"and {candidate['abstentions']} abstentions on the same cases.",
            ]
        )
    (output / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=3, choices=range(1, 5))
    parser.add_argument("--per-label", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--baseline", type=Path, help="Pin the NLP baseline to a local model.")
    parser.add_argument("--candidate", type=Path, help="Also score an evaluated local NLP model.")
    args = parser.parse_args()
    if args.per_label < 1:
        parser.error("--per-label must be positive")

    import torch
    from app.core.config import Settings
    from app.dependencies.services import get_verification_service

    from ai.base.registry import ModelRegistry, RegistryEntry, sha256_file
    from ai.nlp.config import NLPConfig
    from ai.nlp.inference.service import NLPService
    from ai.nlp.models.loader import find_weights_file
    from ai.nlp.models.model_card import NLPModelCard

    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    args.output.mkdir(parents=True, exist_ok=True)
    cases, overlap = prepare_cases(args.dataset, args.per_label, args.seed)
    registry_path = ROOT / "model_artifacts/registry.yaml"
    registry = ModelRegistry.load(registry_path)
    entry = registry.get("nlp_credibility")
    if entry is None:
        raise ValueError("The model registry has no NLP credibility checkpoint.")

    def local_entry(path):
        model_dir = path.resolve()
        card = NLPModelCard.load(model_dir)
        weights = find_weights_file(model_dir)
        if not card.calibrated or weights is None or not (model_dir / "eval_test.json").is_file():
            raise ValueError(
                "A local benchmark checkpoint needs weights and a calibrated evaluation."
            )
        return RegistryEntry(
            model_id=card.model_id,
            version=card.version,
            task=card.task,
            runtime=entry.runtime,
            path=str(model_dir),
            weights_sha256=sha256_file(weights),
            calibrated=True,
        )

    nlp_registry = registry
    if args.baseline:
        entry = local_entry(args.baseline)
        nlp_registry = ModelRegistry(models={"nlp_credibility": entry})
    info = {
        "dataset_sha256": hashlib.sha256(args.dataset.read_bytes()).hexdigest(),
        "dataset_revision": REVISION,
        "seed": args.seed,
        "per_label": args.per_label,
        "excluded_exact_nlp_dataset_overlaps": overlap,
        "model": entry.model_id,
        "weights_sha256": entry.weights_sha256,
    }
    manifest = args.output / "cases.json"
    payload = json.dumps({"info": info, "cases": cases}, indent=2)
    if manifest.exists() and manifest.read_text(encoding="utf-8") != payload:
        raise ValueError("This output directory belongs to a different evaluation.")
    manifest.write_text(payload, encoding="utf-8")
    nlp = NLPService(
        NLPConfig(enable_explanations=False, ner_model_fallback=None), registry=nlp_registry
    )
    proof = get_verification_service(
        Settings(
            _env_file=None,
            model_registry_path=str(registry_path),
            verification_allow_live=True,
            enable_nli_stance_verification=True,
            enable_open_news_rag=True,
            enable_wikipedia_rag=True,
            enable_claimbuster=False,
            enable_google_fact_check=False,
            enable_newsapi=False,
            verification_timeout_seconds=60,
        )
    )
    nli_entry = registry.get("verification_nli")
    if not nli_entry or not (registry.resolve_path(nli_entry) / "model.safetensors").is_file():
        raise FileNotFoundError("The registered NLI model is required for this benchmark.")

    destination = args.output / "results.jsonl"
    rows = {}
    if destination.exists():
        for line in destination.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            rows[row["case_id"]] = row
    pending = [case for case in cases if case["case_id"] not in rows]
    print(f"Prepared {len(cases)} claims. Running {len(pending)} live checks.", flush=True)
    tinybert = {}
    for case in pending:
        tinybert[case["case_id"]] = analyze_nlp(nlp, case["claim"])

    def verify(case):
        start = time.perf_counter()
        try:
            result = proof.verify(text=case["claim"], include_title_as_claim=False)
            proof_result = {
                "status": result.status,
                "verdict": result.overall_verdict,
                "mapped_verdict": (
                    result.overall_verdict if result.overall_verdict in DECISIVE else "abstain"
                ),
                "passages": [
                    passage.model_dump(mode="json") for passage in result.evidence_passages
                ],
                "claims": [claim.model_dump(mode="json") for claim in result.claims],
                "news": result.news_coverage.model_dump(mode="json"),
                "wikipedia": (
                    result.knowledge_base.model_dump(mode="json")
                    if result.knowledge_base is not None
                    else {"status": "unavailable"}
                ),
            }
        except Exception as exc:
            proof_result = {"error": type(exc).__name__}
        proof_result["elapsed_s"] = round(time.perf_counter() - start, 2)
        return {**case, "tinybert": tinybert[case["case_id"]], "fact_proof": proof_result}

    with (
        destination.open("a", encoding="utf-8") as log,
        ThreadPoolExecutor(max_workers=args.workers) as pool,
    ):
        futures = [pool.submit(verify, case) for case in pending]
        for future in as_completed(futures):
            row = future.result()
            rows[row["case_id"]] = row
            log.write(json.dumps(row, ensure_ascii=False) + "\n")
            log.flush()
            if len(rows) % 5 == 0 or len(rows) == len(cases):
                print(f"Completed {len(rows)}/{len(cases)} checks.", flush=True)
    if args.candidate:
        candidate_entry = local_entry(args.candidate)
        candidate = NLPService(
            NLPConfig(enable_explanations=False, ner_model_fallback=None),
            registry=ModelRegistry(models={"nlp_credibility": candidate_entry}),
        )
        predictions = {}
        for row in rows.values():
            row["candidate"] = analyze_nlp(candidate, row["claim"])
            predictions[row["case_id"]] = row["candidate"]
        info["candidate_model"] = candidate_entry.model_id
        info["candidate_weights_sha256"] = candidate_entry.weights_sha256
        (args.output / "candidate_predictions.json").write_text(
            json.dumps({"model": candidate_entry.model_id, "predictions": predictions}, indent=2),
            encoding="utf-8",
        )
    summarize([rows[case["case_id"]] for case in cases], info, args.output)


if __name__ == "__main__":
    main()
