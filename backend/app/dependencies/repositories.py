"""Repository dependency injection providers backed by request-scoped DB sessions."""

from typing import Annotated

from fastapi import Depends

from app.dependencies.database import DbSessionDep
from app.repositories import (
    AnalysisRepository,
    ExtractedLocationRepository,
    ModuleResultRepository,
    UploadedFileMetadataRepository,
)


def get_analysis_repository(db: DbSessionDep) -> AnalysisRepository:
    """Provide an AnalysisRepository bound to the current DB session."""
    return AnalysisRepository(db=db)


def get_module_result_repository(db: DbSessionDep) -> ModuleResultRepository:
    """Provide a ModuleResultRepository bound to the current DB session."""
    return ModuleResultRepository(db=db)


def get_location_repository(db: DbSessionDep) -> ExtractedLocationRepository:
    """Provide an ExtractedLocationRepository bound to the current DB session."""
    return ExtractedLocationRepository(db=db)


def get_file_metadata_repository(db: DbSessionDep) -> UploadedFileMetadataRepository:
    """Provide an UploadedFileMetadataRepository bound to the current DB session."""
    return UploadedFileMetadataRepository(db=db)


AnalysisRepositoryDep = Annotated[AnalysisRepository, Depends(get_analysis_repository)]
ModuleResultRepositoryDep = Annotated[ModuleResultRepository, Depends(get_module_result_repository)]
LocationRepositoryDep = Annotated[ExtractedLocationRepository, Depends(get_location_repository)]
FileMetadataRepositoryDep = Annotated[
    UploadedFileMetadataRepository,
    Depends(get_file_metadata_repository),
]
