"""The agreement between training and serving, and the only thing both sides share.

A model declares what it needs in its manifest; a server declares what it supports. They are
released separately, so an old server may meet a newer model and must be able to refuse it.
"""

from importlib.metadata import version

# Bump when a model's inputs or outputs change meaning (units, class labels, no predict_proba...).
# Adding or removing input features needs no bump: features are compared by name.
CONTRACT_VERSION = 1


def sklearn_minor() -> str:
    """Pickled models are only safe to load on the scikit-learn minor version that wrote them."""
    return ".".join(version("scikit-learn").split(".")[:2])


def requirements(features: list[str]) -> dict:
    """What a model trained in this environment needs from a server."""
    return {"contract": CONTRACT_VERSION, "features": features, "sklearn": sklearn_minor()}


def incompatibility(
    manifest: dict, contracts: set[int], features: set[str], max_run_id: str | None = None
) -> str | None:
    """Return why a server with these capabilities cannot use the model, or None if it can."""
    needs = manifest.get("requires")
    if needs is None:
        return "manifest declares no requirements"
    if max_run_id and manifest["run_id"] > max_run_id:
        return f"newer than the cap {max_run_id}"
    if needs["contract"] not in contracts:
        return f"needs contract {needs['contract']}, server supports {sorted(contracts)}"
    if missing := sorted(set(needs["features"]) - features):
        return f"needs unknown features {missing}"
    if needs["sklearn"] != sklearn_minor():
        return f"needs scikit-learn {needs['sklearn']}, server has {sklearn_minor()}"
    return None
