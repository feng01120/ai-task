"""Error types shared by the ai-task package."""


class AiTaskError(Exception):
    """Base class for expected, user-facing errors."""


class ValidationError(AiTaskError):
    """Input document failed validation."""


class SchemaValidationError(ValidationError):
    """A document does not conform to one of the schemas."""


class StateTransitionError(AiTaskError):
    """An illegal or unsatisfied state transition was requested."""


class NotFoundError(AiTaskError):
    """A required template, skill, run or file was not found."""


class AdapterError(AiTaskError):
    """A retrieval adapter failed."""