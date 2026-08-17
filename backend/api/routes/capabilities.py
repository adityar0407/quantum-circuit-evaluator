from __future__ import annotations

import importlib.metadata as importlib_metadata

from fastapi import APIRouter

from backend.hardware.architecture_presets import list_architecture_presets
from backend.services.resource_estimators.microsoft_qre import ESTIMATOR_KEY
from backend.services.resource_estimators.microsoft_qre import QDK_API
from backend.services.resource_estimators.microsoft_qre import QDK_QEC_MODELS
from backend.services.resource_estimators.physical_qdk_adapter import physical_profile_capabilities
from backend.services.resource_estimators.qre_trace_adapter import SUPPORTED_QRE_OPERATIONS

router = APIRouter()


@router.get("/resource-estimation")
def resource_estimation_capabilities() -> dict:
    available, version, reason = _qdk_status()
    return {
        "estimator": {
            "key": ESTIMATOR_KEY,
            "label": "Microsoft Quantum Resource Estimator",
            "provider": "Microsoft Quantum Development Kit",
            "package": "qdk",
            "package_version": version,
            "api": QDK_API,
            "available": available,
            "unavailable_reason": reason,
            "fallback_available": False,
        },
        "physical_hardware": physical_profile_capabilities(),
        "qec_models": sorted(QDK_QEC_MODELS),
        "native_operations": sorted(SUPPORTED_QRE_OPERATIONS),
    }


@router.get("/architectures")
def architecture_capabilities() -> dict:
    return {"architectures": list_architecture_presets()}


def _qdk_status() -> tuple[bool, str | None, str | None]:
    try:
        from qdk.qre import LatticeSurgery, PSSPC, Trace  # noqa: F401
        from qdk.qre.models.factories import Litinski19Factory  # noqa: F401
        from qdk.qre.models.qec import SurfaceCode, SurfaceCodeLowMove  # noqa: F401
    except (ImportError, ModuleNotFoundError) as exc:
        return False, None, f"Microsoft QRE imports failed ({type(exc).__name__}). Estimation will fail closed."
    try:
        version = importlib_metadata.version("qdk")
    except importlib_metadata.PackageNotFoundError:
        return False, None, "QDK package metadata is unavailable. Estimation will fail closed."
    return True, version, None
