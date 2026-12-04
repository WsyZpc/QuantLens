"""Stable CLI exit codes shared by the W1 tools."""


class W1Error(Exception):
    code = 1


class ConfigError(W1Error):
    code = 2


class SourceError(W1Error):
    code = 3


class ContractError(W1Error):
    code = 4


class NumericError(W1Error):
    code = 5


class TestError(W1Error):
    code = 6


class MissingInput(W1Error):
    code = 7


class IntegrityError(W1Error):
    code = 8
