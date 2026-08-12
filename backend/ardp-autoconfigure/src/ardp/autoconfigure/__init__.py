"""ardp.autoconfigure — 설정 해석과 자동 조립. Spring Boot 의 autoconfigure 대응."""

from ardp.autoconfigure.conditional import Condition, conditional_on_property
from ardp.autoconfigure.context import ApplicationContext, AutoConfigurationError, bootstrap
from ardp.autoconfigure.environment import Environment
from ardp.autoconfigure.observability import (
    ObservabilityError,
    configure_observability,
    is_observability_configured,
)
from ardp.autoconfigure.product import (
    IMMUTABLE_PATHS,
    OVERRIDABLE_PATHS,
    ProductDefinition,
    ProductDefinitionError,
    assert_overlay_is_allowed,
    load_product,
)

__all__ = [
    "IMMUTABLE_PATHS",
    "OVERRIDABLE_PATHS",
    "ApplicationContext",
    "AutoConfigurationError",
    "Condition",
    "Environment",
    "ObservabilityError",
    "ProductDefinition",
    "ProductDefinitionError",
    "assert_overlay_is_allowed",
    "bootstrap",
    "conditional_on_property",
    "configure_observability",
    "is_observability_configured",
    "load_product",
]
