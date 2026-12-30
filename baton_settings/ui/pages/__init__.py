"""Settings pages and the CLI adapter registry."""
from .codebuddy import CodeBuddyPage
from .data import DataPage
from .diagnostics import DiagnosticsPage
from .delegation import RoutingPage, WaitingPage
from .dsh import DeepSeekPage
from .general import GeneralPage

ADAPTERS = (CodeBuddyPage, DeepSeekPage)
