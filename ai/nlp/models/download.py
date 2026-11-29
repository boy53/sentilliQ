"""Explicit CLI for downloading verified pretrained baseline NLP checkpoints."""

import argparse
from datetime import UTC, datetime
from pathlib import Path

from ai.nlp.config import REPO_ROOT
from ai.nlp.models.model_card import NLPModelCard


def download_political_bias_bert(output_dir: Path) -> Path:
    """Download bucketresearch/politicalBiasBERT + bert-base-cased tokenizer locally."""
    from huggingface_hub import HfApi, snapshot_download
    from transformers import AutoTokenizer

    repo_id = "bucketresearch/politicalBiasBERT"
    api = HfApi()
    revision = api.model_info(repo_id).sha

    target_dir = Path(output_dir).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    snapshot_download(repo_id=repo_id, revision=revision, local_dir=str(target_dir))

    tokenizer = AutoTokenizer.from_pretrained("bert-base-cased")
    tokenizer.save_pretrained(str(target_dir))

    card = NLPModelCard(
        model_id="political-bias-bert",
        version="1.0.0",
        task="media_bias",
        base_model=repo_id,
        labels=["left", "center", "right"],
        label_slant={"left": "left", "center": "center", "right": "right"},
        max_length=512,
        temperature=1.0,
        calibrated=False,
        is_baseline=True,
        training_datasets=["upstream_author_corpus_unspecified"],
        license="MIT (per Hugging Face model card)",
        source_url=f"https://huggingface.co/{repo_id}",
        source_revision=revision,
        created_at=datetime.now(UTC),
    )
    return card.save(target_dir)


def main() -> None:
    """CLI entrypoint for downloading supported pretrained baseline models."""
    parser = argparse.ArgumentParser(description="Download pretrained NLP baseline artifacts.")
    parser.add_argument(
        "--preset",
        choices=["political-bias-bert"],
        required=True,
        help="Pretrained Hugging Face preset to download locally.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=REPO_ROOT / "model_artifacts" / "nlp" / "political-bias-bert",
        help="Target local artifact directory.",
    )
    args = parser.parse_args()

    if args.preset == "political-bias-bert":
        card_path = download_political_bias_bert(args.output_dir)
        print(f"Downloaded preset '{args.preset}' and wrote model card to {card_path}")


if __name__ == "__main__":
    main()
