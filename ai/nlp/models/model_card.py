"""Model card metadata schema describing trained NLP checkpoints and label mappings."""

from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, Field, ValidationError, model_validator

from ai.nlp.models.errors import ModelCardError
from ai.nlp.preprocessing.text import PREPROCESSING_VERSION
from shared.contracts.base import ContractBaseModel
from shared.contracts.enums import BiasSlant

NLPTask = Literal["credibility", "media_bias", "loaded_language"]
Polarity = Literal["fake", "reliable"]


class NLPModelCard(ContractBaseModel):
    """Self-describing metadata stored as model_card.json inside each NLP artifact directory."""

    model_id: str = Field(min_length=1, max_length=128)
    version: str = Field(min_length=1, max_length=64)
    task: NLPTask
    base_model: str = Field(min_length=1, max_length=256)
    labels: list[str] = Field(min_length=2, max_length=20)

    label_polarity: dict[str, Polarity] | None = None
    label_slant: dict[str, BiasSlant] | None = None
    biased_label: str | None = None

    max_length: int = Field(default=128, ge=8, le=512)
    temperature: float = Field(default=1.0, gt=0.0)
    calibrated: bool = False
    is_baseline: bool = False

    training_datasets: list[str] = Field(default_factory=list)
    dataset_label_scheme: str | None = None
    license: str | None = None
    source_url: str | None = None
    source_revision: str | None = None
    preprocessing_version: str = PREPROCESSING_VERSION
    created_at: AwareDatetime
    metrics_files: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_task_label_mappings(self) -> "NLPModelCard":
        if len(set(self.labels)) != len(self.labels):
            raise ValueError("NLPModelCard.labels must contain unique label names.")

        label_set = set(self.labels)
        if self.task == "credibility":
            if self.label_polarity is None:
                raise ValueError("label_polarity is required when task is 'credibility'.")
            if set(self.label_polarity.keys()) != label_set:
                raise ValueError("label_polarity keys must exactly match NLPModelCard.labels.")
            polarities = set(self.label_polarity.values())
            if polarities != {"fake", "reliable"}:
                raise ValueError(
                    "label_polarity must map at least one label to 'fake' and one to 'reliable'."
                )
        elif self.task == "media_bias":
            if self.label_slant is None:
                raise ValueError("label_slant is required when task is 'media_bias'.")
            if set(self.label_slant.keys()) != label_set:
                raise ValueError("label_slant keys must exactly match NLPModelCard.labels.")
        elif self.task == "loaded_language":
            if not self.biased_label or self.biased_label not in label_set:
                raise ValueError("biased_label is required and must appear in NLPModelCard.labels.")

        return self

    @classmethod
    def load(cls, model_dir: Path) -> "NLPModelCard":
        """Load and validate model_card.json from a model artifact directory."""
        card_path = Path(model_dir) / "model_card.json"
        if not card_path.is_file():
            raise ModelCardError(f"Missing model_card.json in '{model_dir}'.")
        try:
            return cls.model_validate_json(card_path.read_text(encoding="utf-8"))
        except (OSError, ValidationError) as exc:
            raise ModelCardError(f"Invalid model_card.json in '{model_dir}': {exc}") from exc

    def save(self, model_dir: Path) -> Path:
        """Write model_card.json into the target directory and return its path."""
        target_dir = Path(model_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        card_path = target_dir / "model_card.json"
        card_path.write_text(self.model_dump_json(indent=2), encoding="utf-8")
        return card_path
