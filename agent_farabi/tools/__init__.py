"""Tools module for Farabi agent capabilities."""

from .shell import ShellExecutor, ShellResult
from .filesystem import FilesystemTools, FileInfo
from .git import GitTools
from .web import WebTools
from .code import CodeTools
from .email import EmailManager, Email, EmailDraft
from .slack_tools import SlackTools, SlackMessage, SlackChannel
from .research import ResearchTools, ResearchReport

__all__ = [
    "ShellExecutor", "ShellResult",
    "FilesystemTools", "FileInfo",
    "GitTools",
    "WebTools",
    "CodeTools",
    "EmailManager", "Email", "EmailDraft",
    "SlackTools", "SlackMessage", "SlackChannel",
    "ResearchTools", "ResearchReport",
]
