from collections.abc import Callable
from typing import TypeVar, Any, Protocol, TypeAlias

from events import Events
from typing_extensions import Self

Sign = TypeVar("Sign")
HandlerT = TypeVar("HandlerT", bound=Callable[..., None])
AnyNewValue = Any
AnyOldValue = Any


class EventHandler(Protocol[HandlerT]):
    """Single event handler"""

    __call__: HandlerT

    def __iadd__(self, handler: HandlerT) -> Self:
        """Register event handler"""

    def __isub__(self, handler: HandlerT) -> Self:
        """Unregister event handler"""


class ObservableObjectProtocol(Protocol):
    """Allow classes that do not inherit from ObservableObject to indicate they support the property_changed event."""

    property_changed: EventHandler[Callable[[str, AnyNewValue, AnyOldValue], None]]

    def __init__(self) -> None:
        super().__init__()


class ObservableObject(Events):
    """
    Defines a class with observable property change events.  This is a common pattern for UI frameworks in
    particular where some form of a view layer and some type of model layer need to communicate changes in a decoupled
    way.  However, it is applicable in many other situations as well.

    The property_changed event is used by one or more listeners to respond to property changes.

    _on_property_changed is a convenience method that will only generate an event if the new value does not pass
    the == test with the old value.  This prevents needless events and more importantly endless recursion when two
    objects are listening to each other to stay in sync (e.g., UI and model where a change may originate in either).
    """

    _event_names: tuple[str, ...] = ("property_changed",)

    # type hint for dynamic event function (added by Events):
    property_changed: EventHandler[Callable[[str, AnyNewValue, AnyOldValue], None]]

    def __init__(self):
        super().__init__(self._event_names)

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__()
        cls._event_names += tuple(k for k in cls.__annotations__ if not k.startswith("_"))
        # for k, v in (cls.__annotations__ or {}).items():
        #     print(k)

    def _on_property_changed(self, name: str, new_value: AnyNewValue, old_value: AnyOldValue):
        """
        Generate a property-changed event if the new value does not pass the == test with the old value.

        This is a convenience method for only generating an event when the value has actually changed (as defined by
        `==`).  If `==` is not an appropriate test for a given property, a subclass should override this method for
        handling that property, or the caller should use the property_changed event directly.

        A common pattern for subclasses would be:

        ```
        def set_age(self, value):
            prev, self._age = self._age, value
            self._on_property_changed("age", value, prev)
            # nb:
            # 1) replace the previous value with new one.
            # 2) and only then call the _on_property_changed function,
            # this ensures indirect callbacks will see the eventual public property/attribute new value too.
        ```

        This will only generate an event if the new value is different from the old value and update the member variable
        with the new value if it changed.

        Args:
            name (str): Name of the property that changed.
            new_value: New value of the property.
            old_value: Old/current value of the property.
        """
        if old_value == new_value:
            return old_value

        self.property_changed(name, new_value, old_value)
        return new_value


EventsCallbacksT: TypeAlias = tuple[tuple[EventHandler, Callable], ...]


def register_events_callbacks(events_callbacks: EventsCallbacksT) -> None:
    for evt, cb in events_callbacks:
        evt += cb


def unregister_events_callbacks(events_callbacks: EventsCallbacksT) -> None:
    for evt, cb in events_callbacks:
        evt -= cb
