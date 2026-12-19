class ManifestError(Exception):
    """Base error for manifest loading and generation."""


class ManifestClassKeyError(ManifestError):
    """Invalid or unresolvable manifest class key."""


class ManifestBuildError(ManifestError):
    """Error encountered while scanning or generating manifests."""


class ManifestLoadError(ManifestError):
    """Error encountered while reading or instantiating manifests."""
