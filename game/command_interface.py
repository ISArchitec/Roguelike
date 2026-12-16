from abc import ABC, abstractmethod


class ICommand(ABC):
    @abstractmethod
    def execute(self) -> object | None:
        """Execute the command."""
        pass
