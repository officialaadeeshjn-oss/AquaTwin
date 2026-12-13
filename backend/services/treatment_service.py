"""
Treatment Service module wrapper for AquaTwin v2.
Re-exports treatment design classes and TreatmentService from backend.quantum.binding.
"""
from backend.quantum.binding import (
    AdsorbentModel,
    AdsorptionModeler,
    BindingCalculator,
    BindingResult,
    TreatmentService,
)

__all__ = [
    "BindingResult",
    "AdsorbentModel",
    "BindingCalculator",
    "AdsorptionModeler",
    "TreatmentService",
]
