# ruff: noqa: I001
# @om-recommended-import-alias "ap"
import argparse

lazy from .cli import (
    ArgparseCli as Cli,
)

lazy from .parsers import (
    ArgparseArg as Arg,
    argparse_arg as arg,
    argparse_arg_ as arg_,

    ArgparseCmdFn as CmdFn,
    ArgparseCmd as Cmd,
    argparse_cmd as cmd,

    configure_argparse_parser_class_parser as configure_parser_class_parser,
)

lazy from .utils import (
    NoExitArgumentParser,
)


##


SUPPRESS = argparse.SUPPRESS

OPTIONAL = argparse.OPTIONAL
ZERO_OR_MORE = argparse.ZERO_OR_MORE
ONE_OR_MORE = argparse.ONE_OR_MORE
PARSER = argparse.PARSER
REMAINDER = argparse.REMAINDER

HelpFormatter = argparse.HelpFormatter
RawDescriptionHelpFormatter = argparse.RawDescriptionHelpFormatter
RawTextHelpFormatter = argparse.RawTextHelpFormatter
ArgumentDefaultsHelpFormatter = argparse.ArgumentDefaultsHelpFormatter

MetavarTypeHelpFormatter = argparse.MetavarTypeHelpFormatter

ArgumentError = argparse.ArgumentError
ArgumentTypeError = argparse.ArgumentTypeError

Action = argparse.Action
BooleanOptionalAction = argparse.BooleanOptionalAction
SubParsersAction = argparse._SubParsersAction  # noqa

FileType = argparse.FileType

Namespace = argparse.Namespace

ArgumentParser = argparse.ArgumentParser
