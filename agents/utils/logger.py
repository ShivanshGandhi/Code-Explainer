"""
Logger configuration with structured logging.
"""
import logging
import sys
import os
from typing import Optional

# Get log level from environment
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

def setup_logger(name: str, level: Optional[str] = None) -> logging.Logger:
    """
    Create a configured logger instance.
    
    Args:
        name: Logger name (usually __name__)
        level: Optional override for log level
    
    Returns:
        Configured logger instance
    """
    logger = logging.getLogger(name)
    
    if not logger.handlers:
        # Set level
        log_level = getattr(logging, level or LOG_LEVEL, logging.INFO)
        logger.setLevel(log_level)
        
        # Create console handler
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(log_level)
        
        # Create formatter
        formatter = logging.Formatter(
            '%(asctime)s | %(name)s | %(levelname)s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        handler.setFormatter(formatter)
        
        logger.addHandler(handler)
    
    return logger

class AgentLogger:
    """Logger wrapper for agents with context tracking."""
    
    def __init__(self, agent_name: str):
        self.agent_name = agent_name
        self._logger = setup_logger(f"agents.{agent_name}")
        self.context = {}
    
    def set_context(self, **kwargs):
        """Set context for log messages."""
        self.context.update(kwargs)
    
    def _format_message(self, message: str) -> str:
        """Format message with context."""
        if self.context:
            ctx = " | ".join(f"{k}={v}" for k, v in self.context.items())
            return f"[{ctx}] {message}"
        return message
    
    def debug(self, message: str):
        self._logger.debug(self._format_message(message))
    
    def info(self, message: str):
        self._logger.info(self._format_message(message))
    
    def warning(self, message: str):
        self._logger.warning(self._format_message(message))
    
    def error(self, message: str):
        self._logger.error(self._format_message(message))

# Convenience alias
Logger = AgentLogger
