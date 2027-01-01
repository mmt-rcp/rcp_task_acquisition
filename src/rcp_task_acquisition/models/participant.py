import dataclasses
import typing


ParticipantIdType: typing.TypeAlias = str


@dataclasses.dataclass(kw_only=True)
class Participant:
    id: ParticipantIdType = ""
    age: int = 0
    first_name: str = ""
    last_name: str = ""
    diagnosis: str = ""

    def __repr__(self) -> str:
        return f"Participant(id={self.id!r})"

    @property
    def display_name(self) -> str:
        return f"Id: {self.id}, Name: Last: {self.last_name}, First: {self.first_name}"

    @staticmethod
    def is_no_patient(patient: "Participant | None") -> bool:
        return patient is None or patient is no_participant

    @classmethod
    def filter_no_participant(cls, patient: "Participant | None") -> "Participant | None":
        if patient is None:
            return None
        if cls.is_no_patient(patient):
            return None
        return patient


no_participant = Participant(id="no_participant")
