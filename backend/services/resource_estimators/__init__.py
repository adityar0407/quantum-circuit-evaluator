from __future__ import annotations

from backend.services.resource_estimators.base import ResourceEstimator, ResourceEstimatorError


def get_resource_estimator(key: str) -> ResourceEstimator:
    estimators = _build_estimators()

    try:
        return estimators[key]
    except KeyError as exc:
        supported = ", ".join(sorted(estimators))
        raise ResourceEstimatorError(f"Unsupported resource estimator '{key}'. Supported estimators: {supported}") from exc


def _build_estimators() -> dict[str, ResourceEstimator]:
    from backend.services.resource_estimators.microsoft_qre import MicrosoftQreEstimator

    estimator = MicrosoftQreEstimator()
    return {estimator.key: estimator}
