"""
state_machine.py — Thread-safe state machine for the Jarvis voice pipeline lifecycle.
Defines the 6 states (OFF, STANDBY, ACTIVE_LISTENING, PROCESSING, RESPONDING, PASSIVE_LISTENING).
"""

import logging
from enum import Enum, auto
import threading
from typing import Dict, List, Callable, Any

logger = logging.getLogger(__name__)

class VoiceState(Enum):
    OFF = auto()
    STANDBY = auto()
    ACTIVE_LISTENING = auto()
    PROCESSING = auto()
    RESPONDING = auto()
    PASSIVE_LISTENING = auto()

class StateMachine:
    def __init__(self, initial_state: VoiceState = VoiceState.OFF):
        self._lock = threading.Lock()
        self._current_state = initial_state
        
        # Events to block/wait on transitions if needed
        self._events: Dict[VoiceState, threading.Event] = {
            state: threading.Event() for state in VoiceState
        }
        self._events[self._current_state].set()
        
        # Callback registries
        self._on_enter_callbacks: Dict[VoiceState, List[Callable[[], Any]]] = {
            state: [] for state in VoiceState
        }
        
        # Allowed transitions map
        # Note: transitions to STANDBY and OFF are allowed from any state for error handling/shutdown
        self._transitions: Dict[VoiceState, List[VoiceState]] = {
            VoiceState.OFF: [VoiceState.STANDBY],
            VoiceState.STANDBY: [VoiceState.ACTIVE_LISTENING, VoiceState.OFF],
            VoiceState.ACTIVE_LISTENING: [VoiceState.PROCESSING, VoiceState.PASSIVE_LISTENING, VoiceState.STANDBY, VoiceState.OFF],
            VoiceState.PROCESSING: [VoiceState.RESPONDING, VoiceState.PASSIVE_LISTENING, VoiceState.STANDBY, VoiceState.OFF],
            VoiceState.RESPONDING: [VoiceState.PASSIVE_LISTENING, VoiceState.STANDBY, VoiceState.OFF],
            VoiceState.PASSIVE_LISTENING: [VoiceState.ACTIVE_LISTENING, VoiceState.PROCESSING, VoiceState.STANDBY, VoiceState.OFF],
        }

    def get_state(self) -> VoiceState:
        with self._lock:
            return self._current_state

    def set_state(self, new_state: VoiceState) -> bool:
        """
        Transition to a new state if the transition is allowed.
        Triggers corresponding 'on_enter' callbacks.
        Returns True if transition succeeded, False otherwise.
        """
        with self._lock:
            old_state = self._current_state
            if old_state == new_state:
                return True
                
            # Check if transition is allowed
            allowed = self._transitions.get(old_state, [])
            if new_state not in allowed and new_state not in [VoiceState.STANDBY, VoiceState.OFF]:
                logger.warning(f"Illegal state transition attempted: {old_state.name} -> {new_state.name}")
                return False
                
            logger.info(f"State transition: [{old_state.name} -> {new_state.name}]")
            
            # Reset old event, set new event
            self._events[old_state].clear()
            self._current_state = new_state
            self._events[new_state].set()
            
            # Retrieve callbacks to execute outside the lock to prevent deadlocks
            callbacks = list(self._on_enter_callbacks[new_state])
            
        # Execute callbacks outside the lock
        for callback in callbacks:
            try:
                callback()
            except Exception as e:
                logger.error(f"Error in state callback for {new_state.name}: {e}", exc_info=True)
                
        return True

    def wait_for_state(self, state: VoiceState, timeout: float = None) -> bool:
        """Blocks until the state machine enters the specified state."""
        return self._events[state].wait(timeout)

    def register_on_enter(self, state: VoiceState, callback: Callable[[], Any]):
        """Registers a callback to run when transitioning into the specified state."""
        with self._lock:
            self._on_enter_callbacks[state].append(callback)

    def clear_callbacks(self, state: VoiceState = None):
        """Clears callbacks. If state is None, clears all callbacks."""
        with self._lock:
            if state is None:
                for s in VoiceState:
                    self._on_enter_callbacks[s].clear()
            else:
                self._on_enter_callbacks[state].clear()
